# ChannelForge Alpha 4.6.6

- Roku has a rebuilt Home, live guide, Rewind Cinema, Continue Watching, Favorites and System using the Fire TV branding, typography and cassette artwork.
- Roku guide discovery combines channels from participating Studios. Studio filters, guide search, rating order and local program times are available from the guide.
- Fixed Roku remote focus traps, including empty Continue Watching, and kept channel controls visible while changing live channels. Background guide refresh preserves the selected channel.
- Roku movie controls include pause/resume, rewind, quality and eject. Playback history retains your position when you return to Rewind Cinema.
- Movie seeking on Roku shows scene thumbnails from an active Studio playback session. Preview generation has a bounded cache, timeout and concurrency limit; guide browsing leaves it idle.
- Windows and Linux Studio now have an **M3U & XMLTV links** action on Channels, with selectable public guide URLs, copy buttons and file downloads under **Guide & playlist**.
- Studio starts channel creation with the name, number, rating, resolution and bitrate together. Number availability is checked while typing and before proceeding to content selection.
- Deleted channels release their public number. Reservations for channels that remain offline for seven days expire; a short outage keeps the number reserved.
- Fire TV and Android Check for Update rechecks the current release rather than reopening a cached update result.
- Roku uses the current SceneGraph observer model and responds to memory pressure by releasing offscreen artwork.
- Roku keeps a small diagnostics queue and retries a report after a missed shutdown upload. Reports contain allowlisted technical metrics only.
- Existing Studio keys, directory registration and accepted relay routes are retained. This update does not replace the relay enrollment or publishing system.

Roku Store availability depends on Roku certification. The developer ZIP remains available for sideloading; it is not an Android APK.
