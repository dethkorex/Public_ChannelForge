import importlib.util
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

spec=importlib.util.spec_from_file_location('moderation_guard',Path(__file__).parents[1]/'relay/moderation.py')
guard=importlib.util.module_from_spec(spec);spec.loader.exec_module(guard)


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        root=Path(self.temp.name);db=root/'enroll.sqlite'
        with closing(sqlite3.connect(db)) as conn, conn:
            conn.execute('CREATE TABLE enrollment (studio TEXT,port INTEGER)');conn.execute('INSERT INTO enrollment VALUES(?,?)',('a'*32,18200))
        self.prefix='/studio/'+'b'*16
        self.policy=guard.Policy([{'origin':'https://relay.example'+self.prefix,'remote_port':18200}],db,root/'policy.json')
        self.document={'generated_at':int(time.time()),'studios':[],'restrictions':[{'creator':'a'*32,'channel':'blocked','expires':0}]}
        self.policy.accept(self.document)

    def test_scope_expiry_restore_and_immutable_segment_session(self):
        p=self.policy;prefix=self.prefix
        self.assertTrue(p.restriction(prefix+'/live/blocked.m3u8')[3])
        self.assertTrue(p.restriction(prefix+'/live/allowed/../blocked.m3u8')[3])
        self.assertFalse(p.restriction(prefix+'/live/allowed.m3u8')[3])
        self.assertTrue(p.restriction(prefix+'/api/public/program-art?channel=blocked&id=123')[3])
        self.assertFalse(p.restriction(prefix+'/api/public/program-art?channel=allowed&id=123')[3])
        self.assertFalse(p.restriction('/studio/'+'c'*16+'/live/blocked.m3u8')[3])
        p.learn(prefix,'/broadcast/blocked/master.m3u8',b'/ffmpeg-stream/deadbeef/index.m3u8')
        self.assertTrue(p.restriction(prefix+'/ffmpeg-stream/deadbeef/segment1.ts')[3])
        self.document['restrictions'][0]['expires']=int(time.time())-1;p.accept(self.document)
        self.assertFalse(p.restriction(prefix+'/live/blocked.m3u8')[3])
        self.document['restrictions']=[];p.accept(self.document)
        self.assertFalse(p.restriction(prefix+'/ffmpeg-stream/deadbeef/segment1.ts')[3])

    def test_metadata_removes_only_target_from_json_m3u_and_namespaced_xmltv(self):
        value=guard.filter_body('/api/public/channels',b'{"channels":[{"id":"blocked"},{"id":"allowed"}]}',{'blocked'})
        self.assertEqual(json.loads(value)['channels'],[{'id':'allowed'}])
        xml=b'<tv><channel id="public-channelforge.blocked"/><channel id="public-channelforge.allowed"/><programme channel="public-channelforge.blocked"/><programme channel="public-channelforge.allowed"/></tv>'
        filtered=guard.filter_body('/exports/guide.xml',xml,{'blocked'})
        self.assertNotIn(b'.blocked',filtered);self.assertIn(b'.allowed',filtered)
        m3u=b'#EXTM3U\n#EXTINF:-1,Blocked\nhttps://relay.example/live/blocked.m3u8\n#EXTINF:-1,Allowed\nhttps://relay.example/live/allowed.m3u8\n'
        filtered=guard.filter_body('/exports/channels.m3u',m3u,{'blocked'})
        self.assertNotIn(b'Blocked',filtered);self.assertIn(b'Allowed',filtered)

    def test_mandatory_upgrade_preserves_same_identity_and_health_recovery(self):
        self.document.update(minimum_creator_version='4.6.8',studios=[{'id':'a'*32,'status_url':'https://relay.example'+self.prefix+'/api/public/channels','version':'4.6.7'}])
        self.policy.accept(self.document)
        self.assertTrue(self.policy.restriction(self.prefix+'/live/allowed.m3u8')[3])
        self.assertFalse(self.policy.restriction(self.prefix+'/api/public/origin?check=123')[3])
        self.assertFalse(self.policy.restriction(self.prefix+'/api/public/channels?guide=brief')[3])
        self.document['studios'][0]['version']='4.6.8';self.policy.accept(self.document)
        self.assertFalse(self.policy.restriction(self.prefix+'/live/allowed.m3u8')[3])
        self.assertTrue(self.policy.restriction(self.prefix+'/live/blocked.m3u8')[3])

    def test_http_auth_check_and_query_metadata_do_not_expose_creator_controls(self):
        class Origin(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_GET(self):
                self.assertHost = self.headers.get('Host')
                body=b'{"channels":[{"id":"blocked"},{"id":"allowed"}]}'
                self.send_response(200);self.send_header('X-ChannelForge-Version','4.6.8');self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(body)
        origin=ThreadingHTTPServer(('127.0.0.1',0),Origin)
        self.policy.ports[self.prefix]=origin.server_port
        gateway=guard.Server(('127.0.0.1',0),guard.handler(self.policy))
        for server in (origin,gateway):
            threading.Thread(target=server.serve_forever,daemon=True).start()
            self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
        def request(route,original):return urlopen(Request(f'http://127.0.0.1:{gateway.server_port}'+route,headers={'X-Original-URI':self.prefix+original}),timeout=3)
        with self.assertRaises(HTTPError) as e:request('/check','/live/blocked.m3u8')
        self.assertEqual(e.exception.code,403);e.exception.close()
        with request('/check','/live/allowed.m3u8') as r:self.assertEqual(r.status,204)
        with request('/metadata?guide=brief','/api/public/channels?guide=brief') as r:
            self.assertEqual(json.load(r)['channels'],[{'id':'allowed'}])
            self.assertEqual(r.headers['Access-Control-Allow-Origin'],'*')
            self.assertEqual(r.headers['X-ChannelForge-Version'],'4.6.8')
        with self.assertRaises(HTTPError) as e:request('/metadata','/api/config')
        self.assertEqual(e.exception.code,404);e.exception.close()


if __name__=='__main__':unittest.main()
