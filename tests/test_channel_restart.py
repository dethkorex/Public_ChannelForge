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
                self.assertEqual(saved["playback_mode"], "shuffle_in_order" if mode == "shuffle" else mode)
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

    def test_upgrade_retires_persisted_shuffle_once_without_touching_registration_or_other_channels(self):
        items = [dict(id=str(ep), key=f"/library/metadata/{ep}", title=f"Episode {ep}", series="A", type="episode",
                      season=1, episode=ep, duration_ms=1800000) for ep in (6, 1, 2)]
        items += [dict(id=str(year), key=f"/library/metadata/{year}", title=f"Film {year}", type="movie", year=year,
                       duration_ms=7200000) for year in (2025, 1999)]
        old = dict(id="legacy", name="Legacy", number="1", items=items, playback_mode="shuffle", shuffle_seed="a"*16,
                   lineup_seed="b"*16, schedule_anchor="2026-01-01T00:00:00+00:00", repeat_on_air=True, branding={"enabled":False})
        other = {**old,"id":"unrelated","number":"2","playback_mode":"custom"}
        app.atomic_json(app.CHANNELS_FILE,[old,other])
        app.persistent_client_identifier()
        settings = app.CONFIG_FILE.read_bytes()
        app.PUBLISH_CHANGED.clear()
        with mock.patch.object(app,"start_ffmpeg_session") as encode:
            app.ensure_files()
            encode.assert_not_called()
        saved, unchanged = app.channels()
        self.assertEqual(saved["playback_mode"],"mixed_rotation")
        self.assertEqual(saved["mixed_rotation_version"],app.MIXED_ROTATION_VERSION)
        self.assertEqual(saved["items"],items)
        self.assertEqual(saved["lineup_seed"],old["lineup_seed"])
        self.assertNotIn("shuffle_seed",saved)
        self.assertEqual(unchanged,other)
        self.assertEqual(app.CONFIG_FILE.read_bytes(),settings)
        self.assertTrue(app.PUBLISH_CHANGED.is_set())
        lineup=app.scheduled_items(saved)
        self.assertEqual(lineup[0]["episode"],1)
        self.assertEqual([i["episode"] for i in lineup if i.get("series")],[1,2,6])
        self.assertEqual([i["year"] for i in lineup if i.get("type")=="movie"],[1999,2025])
        app.ensure_files()
        self.assertEqual(app.channels()[0],saved)

    def test_restart_also_repairs_a_legacy_channel_without_requiring_startup_migration(self):
        for movies in (False, True):
            with self.subTest(movies=movies):
                items=[dict(id=str(ep),title=f"Episode {ep}",series="Show",type="episode",season=1,episode=ep) for ep in (5,1,2)]
                if movies:items.append(dict(id="film",title="Film",type="movie",year=2000))
                old=dict(id="legacy",name="Legacy",number="1",items=items,playback_mode="shuffle",shuffle_seed="a"*16,
                         schedule_anchor="2026-01-01T00:00:00+00:00",repeat_on_air=True,branding={"enabled":False})
                app.atomic_json(app.CHANNELS_FILE,[old])
                saved=app.update_channel_run("legacy","refresh")
                self.assertEqual(saved["playback_mode"],"mixed_rotation" if movies else "shuffle_in_order")
                self.assertEqual(app.schedule_position(saved)["item"]["episode"],1)
                self.assertEqual(saved["items"],items)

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
