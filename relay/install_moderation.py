"""Install the loopback guard without replacing Studio keys, slots or video transport."""
import base64
import json
import os
from pathlib import Path
import subprocess
import time
from urllib.request import urlopen

# Populated by the release preparation script; contains no credentials.
PROGRAM = '__MODERATION_PROGRAM__'


def patch_config(text):
    # Enrollment already requires its broker credential and is independent of
    # media moderation availability, including during a guard service upgrade.
    marker='location = /internal/enroll {'
    if marker in text and marker+'\n            auth_request off;' not in text:
        text=text.replace(marker,marker+'\n            auth_request off;')
    if '# ChannelForge moderation guard' in text:return text
    host=json.loads(Path('/etc/channelforge-relay/slots.json').read_bytes())[0]['origin'].split('/')[2]
    marker='server_name '+host+';'
    if text.count(marker)!=1:raise ValueError('Cannot identify the managed public server safely.')
    guard=r'''
        # ChannelForge moderation guard
        auth_request /_cf_moderation;
        location = /_cf_moderation {
            internal;
            auth_request off;
            proxy_pass http://127.0.0.1:18100/check;
            proxy_pass_request_body off;
            proxy_set_header Content-Length "";
            proxy_set_header X-Original-URI $request_uri;
        }
        location ~ "^/studio/[a-f0-9]{16}/(api/public/channels|exports/(guide\\.xml|channels\\.m3u)|(?:live|vault)/[A-Za-z0-9_-]+\\.m3u8|broadcast/[A-Za-z0-9_-]+/(?:master|firetv|[a-f0-9]{24}/(?:economy|balanced|hd))\\.m3u8|ffmpeg-stream/[A-Za-z0-9_-]+/index(?:_(?:economy|balanced|hd))?\\.m3u8)$" {
            if ($request_method !~ ^(GET|HEAD)$) { return 405; }
            proxy_pass http://127.0.0.1:18100/metadata;
            proxy_set_header X-Original-URI $uri$is_args$args;
            proxy_set_header Connection "";
            add_header X-ChannelForge-Relay vps always;
        }
'''
    # A variable-free proxy_pass URI is not permitted inside a regex location.
    guard=guard.replace('proxy_pass http://127.0.0.1:18100/metadata;', 'rewrite ^ /metadata break;\n            proxy_pass http://127.0.0.1:18100;')
    # Preserve the original normalized URI across the rewrite.
    guard=guard.replace('rewrite ^ /metadata break;', 'set $cf_original_uri $uri$is_args$args;\n            rewrite ^ /metadata break;').replace('proxy_set_header X-Original-URI $uri$is_args$args;\n            proxy_set_header Connection', 'proxy_set_header X-Original-URI $cf_original_uri;\n            proxy_set_header Connection')
    return text.replace(marker,marker+guard)


def run(*args):return subprocess.run(args,check=True,capture_output=True,text=True)


def main():
    import pwd
    if os.geteuid()!=0:raise SystemExit('Run with sudo.')
    config=Path('/etc/channelforge-relay/managed-nginx.conf');original=config.read_text()
    proposed=patch_config(original)
    account=pwd.getpwnam('channelforge-relay')
    root=Path('/var/lib/channelforge-moderation');root.mkdir(mode=0o700,exist_ok=True);os.chown(root,account.pw_uid,account.pw_gid)
    program=Path('/opt/channelforge-relay/moderation.py');program.write_bytes(base64.b64decode(PROGRAM));program.chmod(0o644)
    service=Path('/etc/systemd/system/channelforge-moderation.service')
    service.write_text('''[Unit]
Description=ChannelForge public moderation guard
After=network-online.target channelforge-enrollment.service
Wants=network-online.target
[Service]
User=channelforge-relay
Group=channelforge-relay
EnvironmentFile=/etc/channelforge-relay/enrollment.env
ExecStart=/usr/bin/python3 /opt/channelforge-relay/moderation.py
Restart=on-failure
RestartSec=2
StateDirectory=channelforge-moderation
StateDirectoryMode=0700
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
MemoryMax=160M
TasksMax=80
UMask=0077
[Install]
WantedBy=multi-user.target
''')
    run('systemctl','daemon-reload');run('systemctl','enable','--now','channelforge-moderation.service')
    run('systemctl','restart','channelforge-moderation.service')
    for attempt in range(15):
        try:
            with urlopen('http://127.0.0.1:18100/health',timeout=2) as response:assert json.load(response)['ok']
            break
        except Exception:
            if attempt==14:raise RuntimeError('Guard is not healthy. Existing NGINX config left unchanged.')
            time.sleep(1)
    backup=config.with_name('managed-nginx.conf.before-moderation-'+str(int(time.time())))
    backup.write_text(original);config.write_text(proposed)
    try:
        # A root-run nginx -t can chown its cache to the default nobody user,
        # breaking the non-root live workers. Validate as the service identity.
        run('runuser','-u','channelforge-relay','--','/usr/sbin/nginx','-t','-p','/var/lib/channelforge-managed-relay/','-c',str(config))
        run('systemctl','reload','channelforge-managed-relay.service')
    except Exception:
        config.write_text(original)
        raise RuntimeError('NGINX validation/reload failed. Original config restored; live workers retained.')
    Path('/etc/channelforge-relay/moderation.enabled').write_text('1\n')
    print('ChannelForge moderation guard installed; existing Studio routes and keys preserved.')


if __name__=='__main__':main()
