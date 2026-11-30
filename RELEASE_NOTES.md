# ChannelForge Alpha 4.6.14

- **Fix fragmented movie franchises.** Franchise shuffle now makes broader parent-franchise suggestions instead of splitting every movie subtitle and sequel series into independent groups. It recognizes parent show names inside prefixed movie titles, compact spellings and diacritics. This prevents a later film from taking an independent turn ahead of its earlier TV series when the titles belong in the same group.
- **Repair existing groups without rebuilding a channel.** Open **Arrange lineup → Review franchise groups → Refresh suggestions**. Review the proposed names, choose **Use these groups**, then save. Refreshing suggestions alone does not change the saved channel. Deliberate custom groups remain intact until you choose to replace them.
- **Honest date warnings.** Arrange lineup and playback preview now report missing episode air dates and undated movies. Films stay in release order inside each franchise, but missing episode dates can delay insertion until a known date boundary or the end of an earlier series. Exact story placement needs complete metadata or a custom episode/movie order; the app does not invent air dates.

Update Studio on Windows or Linux through **System → Check for updates**. Existing channels retain their saved clock and grouping until you apply an edit. Saving changed groups starts the revised lineup from its beginning. Channel identities, selections, relay keys and VPS routes are preserved. Viewers on all supported platforms receive the resulting schedule from Studio.

Franchise shuffle rotates between franchise groups. Release order is maintained **within each group**; movies from different franchises can appear in different calendar-year order as those groups take turns.
