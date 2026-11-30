# ChannelForge Alpha 4.6.15

- **Guide changes reach viewers sooner.** Saving any channel preset regenerates its guide and signals publishing. Windows and Linux TV check lightweight schedule revisions every 15 seconds while visible, refresh changed Studios, and reject delayed responses from older scans. Studio clearly distinguishes an unsaved preset change from a completed save.
- **Channels keep repeating.** Nonempty lineups automatically restart after the last title. Existing completed lineups resume against their stored programming clock, without replacing their channel identity or relay credentials.
- **Real programmes in later guide columns.** Studio supplies a bounded lookahead for long movies and short repeating lineups, including eight real programmes at the rolling 12-hour boundary. Coming-up-next transitions stay out of the displayed programme list. Older Studios with insufficient guide data show one clear availability message instead of empty programme buttons.
- **Fixed desktop guide layout.** On Windows and Linux, the preview, now-playing panel, guide controls, Studio filters and column headings stay in place. Only the channel rows scroll vertically. Compact window controls remain usable without the outer page scrollbar.
- **Android phone launch orientation.** Phones start using the user's orientation setting instead of briefly launching sideways. Android TV and Fire TV continue to use landscape.

Update **Studio and TV → System → Check for updates**. Studio channel selections, IDs, relay keys and existing VPS routes are preserved. Viewers on supported platforms receive the regenerated guide from the updated Studio. Android and Fire TV use the existing signed in-app APK update path; Roku ZIP availability does not change Roku Store certification status.
