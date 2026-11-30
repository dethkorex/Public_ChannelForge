"""Bounded aggregate playback starts. No viewing histories or identifiers on disk."""
from collections import OrderedDict
from contextlib import closing
import re
import sqlite3
import threading
import time


class ActivityCounts:
    def __init__(self, path):
        self.path = path
        self.lock = threading.RLock()
        self.seen = OrderedDict()
        self.cached = ({}, {})
        self.checked = 0
        self.maintained = -1

    def record(self, kind, identity, viewer, now=None):
        now = time.time() if now is None else now
        if kind not in {'live', 'movie'} or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',identity or '') or not re.fullmatch(r'[a-f0-9]{32}',viewer or ''):
            return False
        key = (kind, identity, viewer)
        with self.lock:
            if now-self.seen.get(key,float('-inf')) < 1800:
                self.seen.move_to_end(key)
                self.seen[key] = now
                return False
            try:
                self.path.parent.mkdir(parents=True,exist_ok=True)
                hour = int(now)//3600
                with closing(sqlite3.connect(self.path,timeout=.2)) as db,db:
                    db.execute('CREATE TABLE IF NOT EXISTS plays (kind TEXT, identity TEXT, hour INTEGER, starts INTEGER, PRIMARY KEY(kind,identity,hour))')
                    db.execute('INSERT INTO plays VALUES (?,?,?,1) ON CONFLICT(kind,identity,hour) DO UPDATE SET starts=starts+1',(kind,identity,hour))
                    if self.maintained!=hour:
                        db.execute('DELETE FROM plays WHERE hour<?',(hour-47,))
                    db.execute('DELETE FROM plays WHERE rowid IN (SELECT rowid FROM plays ORDER BY hour DESC,rowid DESC LIMIT -1 OFFSET 50000)')
                self.maintained=hour
                self.seen.pop(key,None)
                self.seen[key] = now
                while len(self.seen)>4096 or self.seen and now-next(iter(self.seen.values()))>=1800:
                    self.seen.popitem(last=False)
                self.checked=0
                return True
            except (OSError,sqlite3.Error):
                return False

    def snapshot(self, now=None):
        now = time.time() if now is None else now
        with self.lock:
            if self.checked and now-self.checked<5:
                return tuple(dict(rows) for rows in self.cached)
            live,movies={},{}
            if self.path.is_file():
                try:
                    with closing(sqlite3.connect(self.path,timeout=.2)) as db:
                        for kind,identity,count in db.execute('SELECT kind,identity,SUM(starts) FROM plays WHERE hour BETWEEN ? AND ? GROUP BY kind,identity',(int(now)//3600-23,int(now)//3600)):
                            (live if kind=='live' else movies)[identity]=int(count)
                except (OSError,sqlite3.Error):
                    pass
            self.cached=(live,movies)
            self.checked=now
            return tuple(dict(rows) for rows in self.cached)
