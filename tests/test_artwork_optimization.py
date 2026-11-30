import io
from contextlib import closing
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import ChannelForge_TV as tv
from tests.creator_fixture import app
from relay.community import configuration


class ArtworkTests(unittest.TestCase):
    def test_channel_tile_is_smaller_and_shares_the_cached_original(self):
        from PIL import Image
        source = io.BytesIO()
        Image.new('RGB',(1920,1080),(30,100,150)).save(source,'JPEG')
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(app,'POSTER_CACHE_DIR',Path(folder)), mock.patch.object(app,'load_plex_image',return_value=(source.getvalue(),'image/jpeg')) as download:
            tile,kind=app.plex_binary('/library/metadata/9/art/123','studio-a','tile')
            cached,_=app.plex_binary('/library/metadata/9/art/123','studio-a','tile')
            self.assertEqual(tile,cached)
            self.assertEqual(kind,'image/jpeg')
            with Image.open(io.BytesIO(tile)) as image:
                self.assertEqual(image.width,320)
                self.assertEqual(image.height,180)
            self.assertLess(len(tile),len(source.getvalue())//3)
            self.assertEqual(download.call_count,1)

    def test_desktop_cache_isolates_studios_sizes_and_expires_mutable_art(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(tv,'UPDATE_DIR',Path(folder)/'updates'):
            first='https://relay.example/studio/a/api/plex/image?path=art&size=poster'
            second=first.replace('/studio/a/','/studio/b/')
            tv.artwork_snapshot(first,b'first','image/jpeg')
            self.assertEqual(tv.artwork_snapshot(first),('image/jpeg',b'first'))
            self.assertIsNone(tv.artwork_snapshot(second))
            self.assertIsNone(tv.artwork_snapshot(first.replace('size=poster','size=backdrop')))
            mutable='https://relay.example/studio/a/api/local/image?id=one'
            with mock.patch.object(tv.time,'time',return_value=1000):tv.artwork_snapshot(mutable,b'local','image/png')
            with mock.patch.object(tv.time,'time',return_value=1301):self.assertIsNone(tv.artwork_snapshot(mutable))
            tv.artwork_snapshot(second,b'{"error":"offline"}','application/json')
            self.assertIsNone(tv.artwork_snapshot(second))

    def test_desktop_cache_evicts_old_images_within_budget(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(tv,'UPDATE_DIR',Path(folder)/'updates'):
            for n in range(18):tv.artwork_snapshot('https://relay.example/api/plex/image?id='+str(n),bytes(2*1024*1024),'image/jpeg')
            with closing(sqlite3.connect(Path(folder)/'viewer-artwork.sqlite3')) as conn:
                self.assertLessEqual(conn.execute('SELECT SUM(length(body)) FROM images').fetchone()[0],32*1024*1024)
            self.assertIsNone(tv.artwork_snapshot('https://relay.example/api/plex/image?id=0'))
            self.assertIsNotNone(tv.artwork_snapshot('https://relay.example/api/plex/image?id=17'))

    def test_artwork_cache_does_not_classify_guides_or_video_as_images(self):
        for path in ['/api/public/channels','/api/public/vault','/broadcast/a/master.m3u8','/ffmpeg-stream/a/segment1.ts']:
            self.assertFalse(tv.artwork_request('https://relay.example/studio/a'+path))
        self.assertTrue(tv.artwork_request('https://relay.example/studio/a/api/plex/image?path=one'))

    def test_relay_artwork_cache_uses_queries_and_studio_namespace(self):
        config=configuration({'relay.example/studio/'+'a'*16:18200},18097)
        self.assertIn('max_size=128m',config)
        self.assertIn('proxy_cache_key "$server_name|$request_uri"',config)
        self.assertIn('proxy_no_cache $wrong_artwork_type',config)
        self.assertIn('proxy_cache_lock on',config)
        self.assertIn('proxy_cache_key "$server_name|$uri"',config) # Existing immutable segment handling.


if __name__=='__main__':unittest.main()
