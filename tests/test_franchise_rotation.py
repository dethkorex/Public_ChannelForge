import unittest
from unittest import mock

from tests.creator_fixture import app


class FranchiseRotationTests(unittest.TestCase):
    def show(self, name, year, group="", source="plex"):
        return [dict(id=f"{name}-{n}", series=name, series_id=name, type="episode", title=f"{name} episode {n}",
                     season=1, episode=n, year=str(year), duration_ms=60000, franchise_group=group, source=source)
                for n in (3, 1, 2)]

    def channel(self, items):
        return app.clean_channel(dict(name="Any creator", number="23", playback_mode="franchise_rotation",
                                      lineup_seed="a" * 32, items=items, branding={"enabled": False}))

    def test_finishes_earlier_series_before_later_series_and_rotates_other_franchises(self):
        for first, second in (("Batman: The Animated Series", "Batman Beyond"),
                              ("Unlisted Universe: The Beginning", "Unlisted Universe: The Future")):
            for source in ("plex", "jellyfin", "local"):
                with self.subTest(first=first, source=source):
                    raw = self.show(second, 1999, source=source) + self.show("Other adventures", 2001, source=source) + self.show(first, 1992, source=source)
                    channel = dict(id="fixture", items=raw, playback_mode="franchise_rotation", lineup_seed="a" * 32)
                    labels = app.rotation_group_labels(raw)
                    self.assertEqual(labels[0], labels[-1])
                    self.assertNotEqual(labels[0], labels[3])
                    lineup = app.scheduled_items(channel)
                    same_franchise = [item for item in lineup if item["series"] in (first, second)]
                    self.assertEqual([(x["series"], x["episode"]) for x in same_franchise],
                                     [(name, episode) for name in (first, second) for episode in (1, 2, 3)])
                    other_positions = [i for i, x in enumerate(lineup) if x["series"] == "Other adventures"]
                    self.assertTrue(all(b - a > 1 for a, b in zip(other_positions, other_positions[1:])))
                    self.assertCountEqual([x["id"] for x in lineup], [x["id"] for x in raw])
                    self.assertEqual(lineup, app.scheduled_items(channel))

    def test_creator_groups_work_for_unrelated_names_and_override_similar_names(self):
        items = self.show("A prequel with no matching title", 2000, "My universe") + self.show("Later saga", 2010, "my UNIVERSE")
        items += self.show("Later saga but unrelated remake", 1980, "Separate continuity")
        channel = self.channel(items)
        lineup = app.scheduled_items(channel)
        grouped = [x for x in lineup if x["franchise_group"].casefold() == "my universe"]
        self.assertEqual([x["series"] for x in grouped], ["A prequel with no matching title"] * 3 + ["Later saga"] * 3)
        self.assertEqual({x["franchise_group"] for x in channel["items"]}, {"My universe", "my UNIVERSE", "Separate continuity"})

    def test_movies_follow_release_order_and_insert_between_correct_episode_air_dates(self):
        episodes = self.show("Any earlier show", 2020, "Shared franchise")
        for item in episodes:
            item["release_date"] = f"2020-01-{item['episode'] * 7:02}"
        future = self.show("Different name sequel series", 2021, "Shared franchise")
        movies = [dict(id=name, type="movie", title=name, franchise_group="Shared franchise", release_date=date)
                  for name, date in (("Film C", "2021-12-31"), ("Film B", "2020-01-10"), ("Film A", "2019-06-01"))]
        lineup = app.scheduled_items(self.channel(movies + future + episodes))
        self.assertEqual([x["id"] for x in lineup], ["Film A", "Any earlier show-1", "Film B", "Any earlier show-2", "Any earlier show-3",
                                                     "Different name sequel series-1", "Different name sequel series-2", "Different name sequel series-3", "Film C"])

    def test_same_year_series_use_available_dates_and_ignore_library_upload_dates(self):
        first, second = self.show("Earlier premiere", 2020, "One"), self.show("Later premiere", 2020, "One")
        for show, date, added in ((first, "2020-01-01", "2030-01-01"), (second, "2020-08-01", "2000-01-01")):
            for item in show:
                item.update(release_date=date, added_at=added)
        lineup = app.scheduled_items(self.channel(second + first))
        self.assertEqual([x["series"] for x in lineup], ["Earlier premiere"] * 3 + ["Later premiere"] * 3)

    def test_movie_only_missing_dates_and_duplicate_items(self):
        items = [dict(id="unknown", title="Unknown date", type="movie", franchise_group="One"),
                 dict(id="new", title="New film", type="movie", year="2020", franchise_group="One"),
                 dict(id="old", title="Original film", type="movie", year="1980", franchise_group="One")]
        lineup = app.scheduled_items(self.channel(items + [items[-1]]))
        self.assertEqual([x["id"] for x in lineup], ["old", "new", "unknown"])
        self.assertEqual(app.franchise_rotation_items([], "a"), [])

    def test_unicode_groups_and_saved_assignments_survive_later_content_additions(self):
        items = self.show("新しい物語：始まり", 2001) + self.show("新しい物語：未来", 2010)
        saved = self.channel(items)
        labels = {x["franchise_group"] for x in saved["items"]}
        self.assertEqual(len(labels), 1)
        self.assertTrue(all(labels))
        updated = self.channel(saved["items"] + self.show("An unrelated new title", 1990))
        self.assertEqual([x["franchise_group"] for x in updated["items"][:6]], [x["franchise_group"] for x in saved["items"]])

    def test_rejects_inconsistent_groups_within_one_series(self):
        items = self.show("A show", 2020, "One")
        items[-1]["franchise_group"] = "Different"
        with self.assertRaisesRegex(ValueError, "same franchise group"):
            self.channel(items)

    def test_preview_positions_groups_and_saved_guide_agree_without_starting_encoders(self):
        sessions_before = dict(app.FFMPEG_SESSIONS)
        payload = dict(name="Test", number="2", items=self.show("Batman Beyond", 1999) + self.show("Batman", 1992),
                       playback_mode="franchise_rotation", lineup_seed="a" * 32, branding={"enabled": False})
        handler = object.__new__(app.Handler)
        handler.path = "/api/channels/lineup-preview"
        handler.body = mock.Mock(return_value=payload)
        handler.send_json = mock.Mock()
        with mock.patch.object(app, "channels", return_value=[]):
            handler.do_POST()
        status, result = handler.send_json.call_args.args
        self.assertEqual(status, 200, result)
        channel = self.channel(payload["items"])
        expected = app.scheduled_items(channel)
        self.assertEqual([payload["items"][x["position"]]["id"] for x in result["items"]], [x["id"] for x in expected])
        self.assertEqual({x["group"] for x in result["groups"]}, {"Batman"})
        anchor = app.parse_timestamp(channel["schedule_anchor"])
        self.assertEqual([slot["item"]["id"] for slot in app.schedule_window(channel, anchor, anchor + app.timedelta(minutes=6))], [x["id"] for x in expected])
        self.assertEqual(app.FFMPEG_SESSIONS, sessions_before)


if __name__ == "__main__":
    unittest.main()
