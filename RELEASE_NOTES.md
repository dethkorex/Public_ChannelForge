# ChannelForge Alpha 4.6.17

- **Fix existing channels stuck on the retired shuffle preset.** Removing Shuffle everything from the picker did not change channels already saved with that preset. Restarting those channels could still begin with a late-season episode. Studio now migrates those saved lineups to episode-ordered rotation and starts the replacement lineup from its beginning once during upgrade.
- **Choose the right replacement automatically.** TV-only channels use Shuffle shows · episodes in order. Channels containing movies use Shows + movies · movies in release order, so films are spread through the rotation and do not become a shuffled block ahead of every show's first episode. Movie-only channels use release order. All selected titles remain included.
- **Repair older saved data on restart or save too.** Imported channels and requests using the retired preset are normalized to a supported ordered preset. The builder no longer retains a hidden option that silently saves the removed preset again.
- **Includes the latest guide and TV fixes.** Edit/Delete/Restart controls, active broadcast handoffs, automatic TV guide refresh, rolling schedules, repeating lineups, the fixed desktop guide layout and Android launch-orientation fix remain included.

Update **Studio and TV → System → Check for updates**. Only channels using the retired Shuffle everything preset are migrated and restarted during this upgrade. Other saved presets and their programming clocks stay unchanged. Subsequent launches do not restart an already migrated channel. Channel identities, numbers, selections, relay keys and VPS routes are preserved.

Restart begins at the first available selected episode of each show; it cannot supply episodes missing from a channel's selection. Custom ordering and chronological presets retain their intended ordering. Programme times use each viewer's local timezone. The Roku ZIP is a developer package, not a claim of Roku Store approval.
