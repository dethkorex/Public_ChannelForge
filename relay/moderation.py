"""Loopback-only moderation guard; video bytes remain on the existing NGINX relay."""
import hashlib
from contextlib import closing
import json
import os
import posixpath
from pathlib import Path
import re
import sqlite3
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, unquote, parse_qs
from urllib.request import Request, urlopen, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError
import xml.etree.ElementTree as ET

DIRECTORY = os.environ.get('CHANNELFORGE_DIRECTORY_URL', 'https://channelforge-directory.fresh-anorak.workers.dev').rstrip('/')
ROOT = Path('/var/lib/channelforge-moderation')
LIMIT = 8*1024*1024


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs): return None


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def version_current(value,minimum):
    if not minimum:return True
    if not re.fullmatch(r'v?[0-9]+\.[0-9]+\.[0-9]+',str(value)):return False
    return tuple(map(int,str(value).removeprefix('v').split('.'))) >= tuple(map(int,minimum.split('.')))


class Policy:
    def __init__(self,slots,database,cache):
        self.ports={urlsplit(s['origin']).path:s['remote_port'] for s in slots}
        self.hosts={urlsplit(s['origin']).path:urlsplit(s['origin']).netloc for s in slots}
        self.database=database;self.cache=cache;self.lock=threading.Lock();self.sessions={}
        self.document={'restrictions':[],'studios':[]};self.identities={};self.last_sync=0
        try:self.accept(json.loads(cache.read_bytes()))
        except (OSError,ValueError,KeyError):pass

    def accept(self,document):
        if not isinstance(document,dict) or not isinstance(document.get('restrictions'),list) or not isinstance(document.get('studios'),list):raise ValueError('Invalid policy')
        if len(document['restrictions'])>10000 or len(document['studios'])>10000:raise ValueError('Policy too large')
        identities={}
        with closing(sqlite3.connect(f'file:{self.database}?mode=ro',uri=True,timeout=2)) as db:
            by_port=dict(db.execute('SELECT port,studio FROM enrollment'))
        for prefix,port in self.ports.items():
            if port in by_port:identities[prefix]=by_port[port]
        for row in document['studios']:
            prefix=urlsplit(row.get('status_url','')).path.removesuffix('/api/public/channels')
            if prefix in self.ports:identities.setdefault(prefix,row['id'])
        for row in document['restrictions']:
            if not re.fullmatch(r'[a-f0-9-]{8,64}',row.get('creator','')) or not re.fullmatch(r'[A-Za-z0-9_-]{0,80}',row.get('channel','')):raise ValueError('Invalid restriction')
        with self.lock:self.document=document;self.identities=identities;self.last_sync=document.get('generated_at',0)

    def sync(self):
        with urlopen(Request(DIRECTORY+'/v1/moderation',headers={'User-Agent':'ChannelForge-Relay-Guard/1'}),timeout=10) as response:
            raw=response.read(LIMIT+1)
        if len(raw)>LIMIT:raise ValueError('Policy too large')
        document=json.loads(raw);self.accept(document)
        temporary=self.cache.with_suffix('.tmp');temporary.write_bytes(raw);temporary.replace(self.cache)
        token=os.environ.get('CHANNELFORGE_RELAY_ENROLL_TOKEN','')
        if token:
            payload={'policy_hash':digest({name:document.get(name,'' if name=='minimum_creator_version' else []) for name in ('minimum_creator_version','restrictions','studios')}),'synced_at':int(time.time()),'guard':'1','slots':len(self.ports),'enforced':Path('/etc/channelforge-relay/moderation.enabled').exists()}
            with urlopen(Request(DIRECTORY+'/v1/relay/ack',data=json.dumps(payload).encode(),headers={'Authorization':'Bearer '+token,'Content-Type':'application/json','User-Agent':'ChannelForge-Relay-Guard/1'}),timeout=10) as response:response.read(8192)

    def restriction(self,path):
        match=re.match(r'^(/studio/[a-f0-9]{16})(/.*)$',posixpath.normpath(unquote(urlsplit(path).path)))
        if not match:return None,'',set(),False
        prefix,relative=match.groups()
        with self.lock:
            creator=self.identities.get(prefix);now=time.time()
            rows=[r for r in self.document['restrictions'] if r['creator']==creator and (not r['expires'] or r['expires']>now)]
            blocked={r['channel'] for r in rows if r['channel']};whole=any(not r['channel'] for r in rows)
            # Publishing is gated, while library scans, update checks and origin
            # health probes remain available so the same keys can reconnect.
            if relative.startswith(('/live/','/broadcast/','/vault/','/ffmpeg-stream/','/hls-proxy/')):
                version=next((r.get('version','') for r in self.document['studios'] if r['id']==creator),'')
                whole=whole or not version_current(version,self.document.get('minimum_creator_version',''))
            channel=re.match(r'^/(?:live|broadcast)/([A-Za-z0-9_-]+)(?:/|\.m3u8$)',relative)
            session=re.match(r'^/ffmpeg-stream/([A-Za-z0-9_-]+)/',relative)
            if session:
                known=self.sessions.get((prefix,session[1]))
                if known:channel_id=known[0]
                else:channel_id=''
            else:channel_id=channel[1] if channel else ''
            if relative=='/api/public/program-art':channel_id=parse_qs(urlsplit(path).query).get('channel',[''])[0]
        return prefix,relative,blocked,whole or channel_id in blocked

    def learn(self,prefix,relative,body):
        channel=re.match(r'^/(?:live|broadcast)/([A-Za-z0-9_-]+)(?:/|\.m3u8$)',relative)
        if not channel:return
        sessions=re.findall(rb'/ffmpeg-stream/([A-Za-z0-9_-]+)/',body)
        with self.lock:
            now=time.time();self.sessions={k:v for k,v in self.sessions.items() if now-v[1]<86400}
            for session in sessions:self.sessions[(prefix,session.decode())]=(channel[1],now)
            while len(self.sessions)>8192:self.sessions.pop(next(iter(self.sessions)))


def filter_body(relative,body,blocked):
    if not blocked:return body
    if relative.startswith('/api/public/channels'):
        data=json.loads(body)
        data['channels']=[c for c in data.get('channels',[]) if c.get('id') not in blocked]
        return json.dumps(data,separators=(',',':')).encode()
    if relative.startswith('/exports/guide.xml'):
        root=ET.fromstring(body)
        xml_ids=blocked|{'public-channelforge.'+channel for channel in blocked}
        for child in list(root):
            if (child.tag=='channel' and child.get('id') in xml_ids) or (child.tag=='programme' and child.get('channel') in xml_ids):root.remove(child)
        return ET.tostring(root,encoding='utf-8',xml_declaration=True)
    if relative.startswith('/exports/channels.m3u'):
        lines=body.decode('utf-8').splitlines();result=[];entry=[]
        for line in lines:
            if line.startswith('#EXTINF:'):
                entry=[line]
            elif entry:
                entry.append(line)
                if not line.startswith('#'):
                    if not any(re.search(r'/(?:live|broadcast)/'+re.escape(ch)+r'(?:/|\.m3u8(?:\?|$))',line) for ch in blocked):result.extend(entry)
                    entry=[]
            else:result.append(line)
        return ('\n'.join(result)+'\n').encode()
    return body


class Server(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self,*args,**kwargs):self.gate=threading.BoundedSemaphore(64);super().__init__(*args,**kwargs)
    def process_request(self,request,address):
        if not self.gate.acquire(False):self.shutdown_request(request);return
        try:super().process_request(request,address)
        except BaseException:self.gate.release();raise
    def process_request_thread(self,*args):
        try:super().process_request_thread(*args)
        finally:self.gate.release()


def handler(policy):
    opener=build_opener(NoRedirect())
    class Handler(BaseHTTPRequestHandler):
        def setup(self):super().setup();self.connection.settimeout(12)
        def log_message(self,*args):pass
        def send(self,status,body=b'',kind='text/plain',version=''):
            self.send_response(status);self.send_header('Content-Type',kind);self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(body)));self.send_header('X-ChannelForge-Relay','vps')
            self.send_header('Access-Control-Allow-Origin','*');self.send_header('X-Content-Type-Options','nosniff')
            if version and re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+',version):self.send_header('X-ChannelForge-Version',version)
            self.end_headers()
            if self.command!='HEAD':self.wfile.write(body)
        def do_HEAD(self):self.do_GET()
        def do_GET(self):
            route=urlsplit(self.path).path
            if route=='/health':return self.send(200,json.dumps({'ok':True,'last_sync':int(policy.last_sync)}).encode(),'application/json')
            original=self.headers.get('X-Original-URI','')
            prefix,relative,blocked,denied=policy.restriction(original)
            if route=='/check':return self.send(403 if denied else 204)
            if denied:return self.send(403,b'Channel unavailable under platform rules.')
            if route!='/metadata' or prefix not in policy.ports:return self.send(404)
            if not (relative in ('/api/public/channels','/exports/guide.xml','/exports/channels.m3u') or re.fullmatch(r'/(?:live|vault)/[A-Za-z0-9_-]+\.m3u8|/broadcast/[A-Za-z0-9_-]+/(?:master|firetv|[a-f0-9]{24}/(?:economy|balanced|hd))\.m3u8|/ffmpeg-stream/[A-Za-z0-9_-]+/index(?:_(?:economy|balanced|hd))?\.m3u8',relative)):
                return self.send(404)
            query=urlsplit(original).query
            address=f'http://127.0.0.1:{policy.ports[prefix]}{prefix}{relative}'+('?' + query if query else '')
            try:
                request=Request(address,headers={'User-Agent':'ChannelForge-Relay-Guard/1','Host':policy.hosts[prefix]},method=self.command)
                with opener.open(request,timeout=18) as response:
                    raw=response.read(LIMIT+1);kind=response.headers.get('Content-Type','application/octet-stream');status=response.status
                    version=response.headers.get('X-ChannelForge-Version','')
                    if not version:
                        match=re.search(r'Public_ChannelForge/([0-9]+\.[0-9]+\.[0-9]+)',response.headers.get('Server',''))
                        version=match[1] if match else ''
                if len(raw)>LIMIT:return self.send(502)
                if self.command!='HEAD':
                    raw=filter_body(relative,raw,blocked);policy.learn(prefix,relative,raw)
                return self.send(status,raw,kind,version)
            except HTTPError as error:
                try:return self.send(error.code,error.read(65536),error.headers.get('Content-Type','application/json'))
                finally:error.close()
            except (OSError,ValueError,ET.ParseError):return self.send(502)
    return Handler


def main():
    ROOT.mkdir(exist_ok=True)
    policy=Policy(json.loads(Path('/etc/channelforge-relay/slots.json').read_bytes()),Path('/var/lib/channelforge-enrollment/slots.sqlite'),ROOT/'policy.json')
    try:policy.sync() # Never enable a new guard without one verified policy.
    except Exception:
        if not policy.last_sync:raise
    def refresh():
        while True:
            time.sleep(10)
            try:policy.sync()
            except Exception:pass # Retain last known restrictions during directory outages.
    threading.Thread(target=refresh,daemon=True).start()
    with Server(('127.0.0.1',18100),handler(policy)) as server:server.serve_forever()


if __name__=='__main__':main()
