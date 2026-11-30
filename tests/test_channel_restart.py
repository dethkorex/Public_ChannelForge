import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tests.creator_fixture import app


class ChannelRestartTests(unittest.TestCase):
    def setUp(self):
        app.atomic_json(app.CONFIG_FILE, {"auto_publish_channels": False})
        app.atomic_json(app.CHANNELS_FILE, [])

    def test_restart_endpoint_resets_every_preset_and_preserves_other_channels_and_keys(self):
        items = [dict(id=show + str(ep), title=show + str(ep), series=show, type="episode",
                      season=1, episode=ep, duration_ms=1800000) for show in ("A", "B") for ep in (2, 1)]
        unrelated = app.save_channel(dict(name="Other", number="99", items=items))
        settings = app.CONFIG_FILE.read_bytes()
        for mode in ("custom", "ordered", "shuffle", "shuffle_in_order", "mixed_rotation", "franchise_rotation", "marathon", "franchise"):
            with self.subTest(mode=mode):
                row = app.save_channel(dict(name="Restart", number="1", playback_mode=mode, items=items,
                    schedule_anchor=(app.datetime.now(app.timezone.utc)-app.timedelta(minutes=40)).isoformat()))
                first = app.scheduled_items(row)[0]
                before = app.public_guide_revision()
                app.PUBLISH_CHANGED.clear()
                handler = object.__new__(app.Handler)
                handler.path = f'/api/channels/{row["id"]}/refresh'
                handler.body = mock.Mock(return_value={})
                handler.send_json = mock.Mock()
                with mock.patch.object(app, "start_ffmpeg_session") as encode:
                    handler.do_POST()
                    encode.assert_not_called()
                code, result = handler.send_json.call_args.args
                self.assertEqual(code, 200, result)
                self.assertTrue(result["restarted"])
                saved = result["channel"]
                self.assertEqual(saved["items"], row["items"])
                self.assertEqual(saved["playback_mode"], mode)
                self.assertEqual(saved["number"], row["number"])
                self.assertNotEqual(saved["schedule_anchor"], row["schedule_anchor"])
                self.assertNotEqual(result["guide_revision"], before)
                position = app.schedule_position(saved)
                self.assertEqual(position["item"]["id"], first["id"])
                self.assertLess(position["offset_ms"], 3000)
                if mode in {"shuffle_in_order", "mixed_rotation", "franchise_rotation", "marathon", "franchise"}:
                    self.assertEqual(first["episode"], 1)
                public = next(c for c in app.public_channel_catalog(extended=True)["channels"] if c["id"] == saved["id"])
                self.assertEqual(public["programs"][0]["title"], first["title"])
                self.assertTrue(app.PUBLISH_CHANGED.is_set())
                self.assertEqual(next(c for c in app.channels() if c["id"] == unrelated["id"]), unrelated)
                self.assertEqual(app.CONFIG_FILE.read_bytes(), settings)
                app.remove_channel(row["id"])

    def test_restart_notifies_same_active_broadcast_without_replacing_urls(self):
        row = app.save_channel(dict(name="Playing", number="2", items=[dict(id="first"), dict(id="second")]))
        feed = app.LivePlayout(lambda _: None, row["schedule_anchor"], row["id"])
        feed.heartbeat("viewer")
        token = feed.token
        feed.sequence = 25
        with mock.patch.dict(app.LIVE_PLAYOUT, {(row["id"], True, True): feed}, clear=True):
            saved = app.update_channel_run(row["id"], "refresh")
            self.assertEqual(feed.run_anchor, saved["schedule_anchor"])
            self.assertEqual(feed.restart_generation, 1)
            self.assertEqual(feed.token, token)
            self.assertEqual(feed.sequence, 25)
            self.assertIn("viewer", feed.viewers)
            self.assertEqual(len(app.LIVE_PLAYOUT), 1)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_real_live_encoder_restarts_at_episode_one_with_monotonic_hls(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            video = folder / "fixture.mp4"
            subprocess.run([shutil.which("ffmpeg"), "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=160x96:rate=12",
                "-t", "60", "-c:v", "libx264", "-threads:v", "1", "-g", "12", str(video)], check=True, timeout=20)
            row = dict(id="restart-live", name="Live", number="3", playback_mode="shuffle_in_order", repeat_on_air=True,
                schedule_anchor=(app.datetime.now(app.timezone.utc)-app.timedelta(seconds=35)).isoformat(),
                branding={"enabled": False}, items=[dict(id=str(ep), title=f"Episode {ep}", type="episode", series="Show",
                    season=1, episode=ep, source="local", file_path=str(video), duration_ms=30000) for ep in (1, 2)])
            app.atomic_json(app.CHANNELS_FILE, [row])
            with (mock.patch.object(app, "STREAM_DIR", folder / "streams"),
                  mock.patch.object(app, "local_libraries", return_value=[{"path": root}]),
                  mock.patch.dict(app.FFMPEG_SESSIONS, {}, clear=True),
                  mock.patch.dict(app.LIVE_PLAYOUT, {}, clear=True)):
                try:
                    handler = object.__new__(app.Handler)
                    handler.send_bytes = mock.Mock()
                    handler.broadcast(row["id"], "master", None, "viewer")
                    feed = next(iter(app.LIVE_PLAYOUT.values()))
                    feed.playlist("economy", "viewer")
                    self.assertEqual(feed.source["id"], "2")
                    token, sequence = feed.token, feed.sequence
                    app.update_channel_run(row["id"], "refresh")
                    deadline = time.monotonic()+20
                    while time.monotonic() < deadline:
                        after = feed.playlist("economy", "viewer")
                        if feed.source["id"] == "1" and feed.sequence > sequence and "#EXT-X-DISCONTINUITY\n" in after:
                            break
                        time.sleep(.1)
                    self.assertIsNone(feed.error)
                    self.assertEqual(feed.source["id"], "1")
                    self.assertGreater(feed.sequence, sequence)
                    self.assertIn("#EXT-X-DISCONTINUITY\n", after)
                    self.assertEqual(feed.token, token)
                    self.assertIs(next(iter(app.LIVE_PLAYOUT.values())), feed)
                    self.assertEqual(len(app.LIVE_PLAYOUT), 1)
                    self.assertEqual(sum(s["process"].poll() is None for s in app.FFMPEG_SESSIONS.values()), 1)
                finally:
                    app.stop_ffmpeg_sessions()


if __name__ == "__main__":
    unittest.main()
