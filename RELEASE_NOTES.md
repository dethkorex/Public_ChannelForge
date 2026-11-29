# ChannelForge Alpha 4.6.10

## VPS directory recovery and direct connections

- ChannelForge's directory database, creator registration, health checks, moderation and channel-number reservations now run on the VPS. Existing Studio identities and key-verification records were migrated.
- Updated Studio and TV apps connect directly to the VPS directory. Older installed apps continue through the compatibility address. Studio automatically recognizes the previous official directory address and retains its creator ID, directory key, saved relay key and assigned route.
- Studio can verify its existing media route directly during a control-service outage. The relay bandwidth proof allows realistic transfer time for the supported broadcast rates, reducing false connection failures.
- Admin distinguishes a verified running origin version from the retained directory record. An unreachable creator's running version remains unverified.
- The VPS has bounded database growth, diagnostic retention, hourly rotated backups, journal limits and low-space protection. Cleanup preserves creator credentials and relay assignments.

Update from System → Check for updates and reopen Studio. Keep existing channels and keys. Public broadcasting still requires Studio 4.6.8 or later; this release does not raise that minimum. A Studio must be running on its host PC and its media source must be available to broadcast. No new physical device compatibility is claimed by this server migration.
