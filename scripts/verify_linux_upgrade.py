"""Exercise the previous public Studio's updater against a built Linux package."""

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
from urllib.request import Request, urlopen


def extract(data, checksums, name, destination):
    entries = {Path(line.split(maxsplit=1)[1].lstrip("*")).name: line.split()[0].lower()
               for line in checksums.decode("utf-8-sig").splitlines() if line.strip()}
    assert hashlib.sha256(data).hexdigest() == entries[name], "Package checksum mismatch"
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        archive.extractall(destination, filter="data")
    return destination / "ChannelForge"


def verify(release, previous):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from Public_ChannelForge import VERSION

    origin = "https://relay.example.ts.net/studio/0123456789abcdef"
    base = f"https://github.com/dethkorex/Public_ChannelForge/releases/download/v{previous}/"
    def download(name):
        with urlopen(Request(base + name, headers={"User-Agent": "ChannelForge-Upgrade-QA"}), timeout=45) as response:
            return response.read(150_000_001)

    with tempfile.TemporaryDirectory(prefix="channelforge-upgrade-qa-") as temp:
        root = Path(temp)
        old_name = f"ChannelForge-{previous}-linux-x64.tar.gz"
        installed = extract(download(old_name), download("SHA256SUMS-Linux.txt"), old_name, root / "installed")
        name = f"ChannelForge-{VERSION}-linux-x64.tar.gz"
        candidate = extract((release / name).read_bytes(), (release / "SHA256SUMS-Linux.txt").read_bytes(), name, root / "candidate")
        data = root / "studio-data"
        data.mkdir(mode=0o700)
        identity = data / "community-relay-identity"
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(identity)], check=True)
        profile = {"origin": origin, "ssh_host": "relay.example.net", "ssh_user": "studio", "ssh_port": 18088,
                   "remote_port": 18091, "host_key": " ".join(identity.with_suffix(".pub").read_text().split()[:2]),
                   "funnel_host": "relay.example.ts.net"}
        fixtures = {
            "config.json": {"creator_id": "a" * 32, "creator_key": "b" * 64, "managed_relay": True, "public_url": origin},
            "managed-community-relay.json": {"creator_id": "a" * 32, "profile": profile},
            "channels.json": [{"id": "existing-channel", "number": "7", "schedule_anchor": "2026-11-28T18:00:00+00:00"}],
        }
        for filename, value in fixtures.items():
            (data / filename).write_text(json.dumps(value), encoding="utf-8")
        before = {entry.name: entry.read_bytes() for entry in data.iterdir()}
        env = {**os.environ, "PUBLIC_CHANNELFORGE_HOME": str(data)}
        # Run the updater shipped in the previous public version, not this checkout.
        subprocess.run([sys.executable, "-c",
                        "import sys; from pathlib import Path; from linux_runtime import install_linux_files; "
                        "install_linux_files(Path(sys.argv[1]), Path.cwd())", str(candidate)],
                       cwd=installed, env=env, check=True)
        assert {entry.name: entry.read_bytes() for entry in data.iterdir()} == before, "Studio data changed during upgrade"
        if os.name != "nt":
            assert identity.stat().st_mode & 0o777 == 0o600, "Relay key permissions changed"
        assert (installed / "web/app.js").read_bytes() == (candidate / "web/app.js").read_bytes()
        assert (candidate / "web/app.js").read_bytes().replace(b"\r\n", b"\n") == (
            Path(__file__).resolve().parents[1] / "web/app.js").read_bytes().replace(b"\r\n", b"\n")
        subprocess.run([sys.executable, "-c",
                        "import sys; import Public_ChannelForge as app; from unittest.mock import patch; "
                        "assert app.VERSION==sys.argv[1]; settings=app.config(); "
                        "check=patch.object(app,'directory_request',side_effect=AssertionError('Unexpected relay re-enrollment')); check.start(); "
                        "assert app.enrolled_relay_origin(settings)==settings['public_url']", VERSION],
                       cwd=installed, env=env, check=True)
        assert {entry.name: entry.read_bytes() for entry in data.iterdir()} == before
    print(f"PASS packaged Studio {previous} to {VERSION}: key, registration, relay route and channels retained; no re-enrollment.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("--previous", default="4.6.8")
    args = parser.parse_args()
    verify(args.release.resolve(), args.previous)
