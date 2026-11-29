# VPS directory and compatibility address

Production state and API execution live at `https://channelforge-vps.tailb58ce4.ts.net/directory`. The VPS runtime in `../vps/` reuses the existing directory API rules with a SQLite adapter. `src/edge-proxy.js` forwards requests from older installed apps, preserving authentication, without Durable Object RPC or KV reads. Its scheduled trigger is disabled.

`channelforge-directory.service` owns `/var/lib/channelforge-directory`. Private credentials remain in `/opt/channelforge-directory/directory.env`. Deploy code separately from state: preserve those paths, `/var/lib/channelforge-enrollment`, the assigned slots and existing relay keys. Moderation reads the directory over loopback. The retired Cloudflare database is a historical backup; do not enable it as a second writable authority. A rollback requires freezing writes and exporting current VPS state first.

Run API tests with `npm test` in this folder. From the repository root, use Node 24 to run `node --import ./directory/vps/loader.mjs --test directory/vps/test.mjs` for native SQLite restart, credential, moderation, retention and proxy checks.

The service bounds SQLite growth and WAL use, diagnostics (10,000 records/platform and 14 days), audits (10,000 and 180 days), and connection observations (30 days). Hourly compressed backups retain at most eight sets within 256 MiB. Low disk space blocks new registrations and diagnostic growth while retaining existing identities and relay-health routes. Permanent moderation and creator key-verification records are retained. Journal limits and the independent 512 MiB media cache bound the other managed consumers. These limits do not cover unrelated software writing to the VPS.

## Historical Cloudflare implementation

# Hosted edge directory

The SQLite-backed StudioIndex stores public registrations, hashed owner keys, heartbeats and probe leases. The migration imports existing KV registrations in pages of 100 and retains their IDs. A failed health probe changes availability while the studio remains registered. Explicit unpublish removes its entry. A catalog refresh carries `registrations_complete` so clients can preserve cached registrations while migration is underway.

Creator negotiates authenticated `POST /v1/creators/<id>/heartbeat` on publication and sends its broadcast state once per minute. Initial registration verifies the public channel status or playlist even when the movie vault is unavailable. Set `OFFLINE_AFTER_SECONDS` to adjust the failed-probe grace period (default 360, range 60–86400). A valid heartbeat wakes an offline route for rechecking. Older Creators remain supported by endpoint probes.

Run `npm ci` and `npm test` in this folder for the isolated Worker and SQLite interruption tests. See [verification and rollback](../../docs/alpha4-directory.md) for baseline comparisons and downgrade instructions.

Deployment requires either the `channelforge.tv` zone or a stable `workers.dev` hostname in a Cloudflare account, plus a KV namespace. The repository includes `.github/workflows/deploy-directory.yml`; add these GitHub repository secrets and run **Deploy global Creator Directory**:

- `CLOUDFLARE_API_TOKEN`
- `CLOUDFLARE_ACCOUNT_ID`
- `CLOUDFLARE_KV_NAMESPACE_ID`

For a manual deployment of the existing directory, run `npx wrangler deploy` from this folder with access to the configured Cloudflare account. The installed clients use [the public directory](https://channelforge-directory.fresh-anorak.workers.dev/v1/catalog).

Creators still host their own streams. The directory hosts discovery and health state, not copyrighted video or Plex credentials.
