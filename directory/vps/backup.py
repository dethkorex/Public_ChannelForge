"""Bounded SQLite backups. Never remove creator registrations or relay keys."""
import gzip
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
import time


def backup(state=Path('/var/lib/channelforge-directory'),destination=Path('/var/lib/channelforge-directory-backups')):
    destination.mkdir(mode=0o700,parents=True,exist_ok=True)
    if shutil.disk_usage(destination).free<1024**3:
        print('backup_skipped_low_space')
        return
    stamp=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())
    for source in state.glob('*.sqlite'):
        if source.is_symlink() or source.stat().st_size>256*1024**2:
            continue
        target=destination/(stamp+'-'+source.name+'.gz')
        with tempfile.TemporaryDirectory(prefix='cf-directory-backup-') as temporary:
            snapshot=Path(temporary)/'state.sqlite'
            with sqlite3.connect(f'file:{source}?mode=ro',uri=True,timeout=10) as db,sqlite3.connect(snapshot) as output:
                db.backup(output,pages=256,sleep=.1)
                if output.execute('PRAGMA integrity_check').fetchone()[0]!='ok':
                    raise RuntimeError('Backup integrity check failed')
            staged=target.with_suffix('.tmp')
            try:
                with snapshot.open('rb') as original,gzip.open(staged,'wb',compresslevel=6) as compressed:
                    shutil.copyfileobj(original,compressed)
                staged.chmod(0o600)
                staged.replace(target)
            finally:
                staged.unlink(missing_ok=True)
    files=sorted(destination.glob('*.gz'),key=lambda f:f.name,reverse=True)
    total=0
    for file in files:
        total+=file.stat().st_size
        # Eight hourly backup sets at most, with an independent 256 MiB budget.
        keep_stamps={f.name.split('-',1)[0] for f in files[:files.index(file)+1]}
        if len(keep_stamps)>8 or total>256*1024**2:file.unlink()
    print('backup_complete')


if __name__=='__main__':
    os.umask(0o077)
    backup()
