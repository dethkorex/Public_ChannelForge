"""Metadata-only variety scheduling, independent of any owner's library."""
import unittest
from unittest import mock

from tests.creator_fixture import app


class MixedRotationTests(unittest.TestCase):
    def items(self, source="plex"):
        episodes = [dict(id=f"{show}-{number}", series_id=show, series=show,
                         title=f"{show} episode {number}", type="episode", season=1,
                         episode=number, duration_ms=60000, source=source)
                    for number in range(40, 0, -1) for show in ("Unknown series alpha", "Unknown series beta")]
        movies = [dict(id=f"film-{number}", title=f"Unrelated film {number}", type="movie", duration_ms=60000, release_date=f"200{number}-01-01",
                       source=source) for number in range(6)]
        return episodes + movies

    def channel(self, items=None, **values):
        return dict(id="stable", playback_mode="mixed_rotation", mixed_rotation_version=app.MIXED_ROTATION_VERSION, lineup_seed="a" * 32,
                    schedule_anchor="2026-11-30T14:33:39+00:00", items=self.items() if items is None else items, **values)

    def test_rotates_any_series_from_first_episode_and_spreads_movies_throughout(self):
        for source in ("plex", "jellyfin", "local"):
            with self.subTest(source=source):
                channel = self.channel(self.items(source))
                lineup = app.scheduled_items(channel)
                self.assertCountEqual([x["id"] for x in lineup], [x["id"] for x in channel["items"]])
                episodes = [x for x in lineup if x["type"] == "episode"]
                self.assertTrue(all(a["series"] != b["series"] for a, b in zip(episodes, episodes[1:])))
                for show in {x["series"] for x in episodes}:
                    self.assertEqual([x["episode"] for x in episodes if x["series"] == show], list(range(1, 41)))
                movie_positions = [i for i, x in enumerate(lineup) if x["type"] == "movie"]
                self.assertEqual([x["id"] for x in lineup if x["type"] == "movie"], [f"film-{n}" for n in range(6)])
                self.assertGreater(movie_positions[0], 0)
                self.assertGreater(movie_positions[-1], len(lineup) * .75)
                self.assertTrue(all(b - a > 1 for a, b in zip(movie_positions, movie_positions[1:])))
                self.assertEqual(lineup, app.scheduled_items({**channel, "items": list(reversed(channel["items"]))}))
                self.assertEqual(lineup, app.scheduled_items(channel))
                self.assertNotEqual(lineup, app.scheduled_items({**channel, "shuffle_seed": "new explicit reshuffle"}))

    def test_regular_episodes_precede_specials_and_only_selected_content_is_used(self):
        items = [dict(id=str(season), type="episode", series="Not a listed franchise", season=season,
                      episode=3, duration_ms=60000) for season in (6, 0, 1, 2)]
        lineup = app.scheduled_items(self.channel(items))
        self.assertEqual([x["season"] for x in lineup], [1, 2, 6, 0])
        self.assertTrue(all(x["episode"] == 3 for x in lineup))

    def test_movies_follow_release_dates_not_library_added_dates_with_stable_fallbacks(self):
        movies = [dict(id="later", type="movie", title="Another sequel", release_date="2019-01-01", added_at="2000-01-01"),
                  dict(id="unknown-a", type="movie"), dict(id="year-only", type="movie", year="1999"),
                  dict(id="original", type="movie", release_date="1977-05-25", added_at="2030-01-01"),
                  dict(id="unknown-b", type="movie"), dict(id="same-day", type="movie", release_date="2019-01-01")]
        episodes = [dict(id=f"ep{n}", type="episode", series="Any show", season=1, episode=n) for n in range(1, 11)]
        for count in (0, 1, 2, 10):
            with self.subTest(episode_count=count):
                lineup = app.scheduled_items(self.channel(movies + episodes[:count]))
                self.assertEqual([x["id"] for x in lineup if x["type"] == "movie"],
                                 ["original", "year-only", "later", "same-day", "unknown-a", "unknown-b"])

    def test_earlier_variety_channels_keep_existing_movie_order_until_explicit_restore(self):
        previous = app.clean_channel(dict(name="Existing", number="1", playback_mode="mixed_rotation", items=self.items()))
        previous.pop("mixed_rotation_version")  # The first public variety build.
        previous["lineup_seed"] = "a" * 32
        expected = app.scheduled_items(previous)
        for restore in (False, True):
            payload = dict(previous, restore_preset=restore, channel_id=previous["id"])
            draft = app.clean_channel(payload, previous["id"])
            app.preserve_lineup_preset(draft, previous, payload)
            self.assertEqual(self.preview(payload, previous), [x["id"] for x in app.scheduled_items(draft)])
            if restore:
                self.assertEqual(draft["mixed_rotation_version"], app.MIXED_ROTATION_VERSION)
                self.assertEqual([x["id"] for x in app.scheduled_items(draft) if x["type"] == "movie"], [f"film-{n}" for n in range(6)])
            else:
                self.assertEqual(app.scheduled_items(draft), expected)

    def test_movies_only_tv_only_uneven_shows_and_identical_names_on_different_servers(self):
        for items in ([x for x in self.items() if x["type"] == "movie"],
                      [x for x in self.items() if x["type"] == "episode"],
                      self.items()[:3] + [dict(self.items()[0], plex_server_id="another")], []):
            with self.subTest(count=len(items)):
                self.assertEqual(len(app.scheduled_items(self.channel(items))), len(items))
        shows = [dict(id=f"{server}-{episode}", title="Episode", series="Same name", series_id="1",
                      plex_server_id=server, season=1, episode=episode)
                 for server in ("one", "two") for episode in (2, 1)]
        lineup = app.scheduled_items(self.channel(shows))
        self.assertTrue(all(a["plex_server_id"] != b["plex_server_id"] for a, b in zip(lineup, lineup[1:])))
        for server in ("one", "two"):
            self.assertEqual([x["episode"] for x in lineup if x["plex_server_id"] == server], [1, 2])

    def preview(self, payload, previous=None):
        handler = object.__new__(app.Handler)
        handler.path = "/api/channels/lineup-preview"
        handler.body = mock.Mock(return_value=payload)
        handler.send_json = mock.Mock()
        with mock.patch.object(app, "channels", return_value=[previous] if previous else []):
            handler.do_POST()
        status, response = handler.send_json.call_args.args
        self.assertEqual(status, 200, response)
        return [payload["items"][x["position"]]["id"] for x in response["items"]]

    def test_preview_honors_each_mode_and_uses_same_seed_as_saved_playback(self):
        for mode in ("mixed_rotation", "shuffle_in_order", "shuffle", "ordered", "franchise"):
            with self.subTest(mode=mode):
                payload = dict(name="Any creator", number="1", playback_mode=mode,
                               lineup_seed="b" * 32, items=self.items(), branding={"enabled": False})
                saved = app.clean_channel(payload)
                expected = [x["id"] for x in app.scheduled_items(saved)]
                self.assertEqual(self.preview(payload), expected)
                self.assertEqual([x["item"]["id"] for x in app.schedule_window(
                    saved, app.parse_timestamp(saved["schedule_anchor"]),
                    app.parse_timestamp(saved["schedule_anchor"]) + app.timedelta(minutes=len(expected)))], expected)

    def test_preview_existing_reshuffle_and_restored_preset_match_save(self):
        previous = app.clean_channel(dict(name="Existing", number="1", playback_mode="mixed_rotation", items=self.items()))
        previous.update(lineup_seed="a" * 32, shuffle_seed="existing reshuffle")
        for restore in (False, True):
            payload = dict(previous, channel_id=previous["id"], restore_preset=restore, lineup_seed="b" * 32)
            draft = app.clean_channel(payload, previous["id"])
            app.preserve_lineup_preset(draft, previous, payload)
            self.assertEqual(self.preview(payload, previous), [x["id"] for x in app.scheduled_items(draft)])
            self.assertEqual(draft["lineup_seed"], "b" * 32 if restore else "a" * 32)
            self.assertEqual(draft.get("shuffle_seed"), None if restore else "existing reshuffle")

    def test_new_channel_never_wraps_into_fictional_pre_creation_last_season(self):
        channel = self.channel()
        anchor = app.parse_timestamp(channel["schedule_anchor"])
        first = app.scheduled_items(channel)[0]
        self.assertEqual(first["episode"], 1)
        self.assertEqual(app.schedule_window(channel, anchor - app.timedelta(hours=1), anchor), [])
        guide = app.schedule_window(channel, anchor - app.timedelta(hours=1), anchor + app.timedelta(minutes=2))
        self.assertEqual(guide[0]["item"], first)
        self.assertEqual(guide[0]["start"], anchor)
        self.assertEqual(app.schedule_position(channel, anchor - app.timedelta(minutes=1))["offset_ms"], 0)
        self.assertEqual(app.schedule_position(channel, anchor)["item"], first)
        later = app.schedule_position(channel, anchor + app.timedelta(minutes=3, seconds=7))
        self.assertEqual(later["item"], app.scheduled_items(channel)[3])
        self.assertEqual(later["offset_ms"], 7000)
        self.assertEqual(channel["schedule_anchor"], anchor.isoformat())

    def test_edit_preserves_existing_clock_and_seed_until_explicit_restart(self):
        previous = app.clean_channel(dict(name="Any channel", number="23", playback_mode="mixed_rotation", items=self.items(),
                                          lineup_seed="a" * 32, schedule_anchor="2026-11-29T10:00:00+00:00"))
        previous.update(repeat_on_air=True, air_until="")
        for restore in (False, True):
            payload = dict(previous, restore_preset=restore, lineup_seed="b" * 32)
            draft = app.clean_channel(payload, previous["id"])
            with (mock.patch.object(app, "channels", return_value=[previous]),
                  mock.patch.object(app, "backup_state"), mock.patch.object(app, "atomic_json"),
                  mock.patch.object(app, "generate_exports")):
                saved = app.write_channel(payload, previous["id"], draft)
            self.assertEqual(saved["lineup_seed"], "b" * 32 if restore else "a" * 32)
            if restore:
                self.assertNotEqual(saved["schedule_anchor"], previous["schedule_anchor"])
                self.assertEqual(app.schedule_position(saved, app.parse_timestamp(saved["schedule_anchor"]))["item"]["episode"], 1)
            else:
                self.assertEqual(saved["schedule_anchor"], previous["schedule_anchor"])
                self.assertEqual(app.scheduled_items(saved), app.scheduled_items(previous))


if __name__ == "__main__":
    unittest.main()
