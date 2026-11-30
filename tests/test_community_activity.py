import sqlite3
from contextlib import closing
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from diagnostic_metrics import ActivityCounts
from tests.creator_fixture import app


class CommunityActivityTests(unittest.TestCase):
    def test_continuous_playback_counts_once_across_qualities_and_heartbeats(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'counts.sqlite3'
            counts = ActivityCounts(path)
            self.assertTrue(counts.record('live','channel','a'*32,now=360000))
            for now in range(360001,370000,300):
                self.assertFalse(counts.record('live','channel','a'*32,now=now))
            self.assertTrue(counts.record('live','channel','b'*32,now=370000))
            self.assertEqual(counts.snapshot(now=370001)[0],{'channel':2})
            # A genuine return after a long absence is a fresh playback start.
            self.assertTrue(counts.record('live','channel','a'*32,now=380000))
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual([column[1] for column in db.execute('PRAGMA table_info(plays)')],['kind','identity','hour','starts'])
            raw=path.read_bytes()
            self.assertNotIn(b'a'*32,raw)
            self.assertNotIn(b'b'*32,raw)

    def test_metadata_reads_are_lazy_and_counts_expire(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'counts.sqlite3'
            counts=ActivityCounts(path)
            self.assertEqual(counts.snapshot(now=360000),({},{}))
            self.assertFalse(path.exists())
            self.assertFalse(counts.record('movie','secret/path','a'*32,now=360000))
            self.assertFalse(counts.record('movie','film','not-a-playback-lease',now=360000))
            self.assertTrue(counts.record('movie','film','a'*32,now=360000))
            self.assertEqual(counts.snapshot(now=360001)[1],{'film':1})
            self.assertEqual(counts.snapshot(now=360000+86400),({},{}))
            counts.record('movie','new','c'*32,now=360000+172800)
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute('SELECT identity FROM plays').fetchall(),[('new',)])

    def test_popular_and_random_discovery_search_the_whole_catalog_without_playback(self):
        rows=[(str(i), 'section', {'title':f'Film {i}', 'year':'2020'}) for i in range(60)]
        with patch.object(app,'unique_vault_movies',return_value=rows),patch.object(app.COMMUNITY_ACTIVITY,'snapshot',return_value=({}, {'59':3})),patch.object(app.subprocess,'Popen') as encoder:
            popular=app.search_public_vault('https://studio.example',{'sort':['popular'],'seed':['session']},0,4)['items']
            self.assertEqual(popular[0]['id'],'59')
            self.assertEqual(popular[0]['audience'],{'recent_plays':3})
            first=app.search_public_vault('https://studio.example',{'sort':['discover'],'seed':['session']},0,4)['items']
            again=app.search_public_vault('https://studio.example',{'sort':['discover'],'seed':['session']},0,4)['items']
            other=app.search_public_vault('https://studio.example',{'sort':['discover'],'seed':['another']},0,4)['items']
            self.assertEqual(first,again)
            self.assertNotEqual([r['id'] for r in first],[r['id'] for r in other])
            encoder.assert_not_called()
