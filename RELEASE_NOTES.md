# ChannelForge Alpha 4.6.19

- **Faster guide artwork.** Small channel cards use smaller images instead of downloading large backdrops. Studio publishes a dedicated thumbnail for new TV clients; viewers also reduce requests to older Studios where supported.
- **Faster repeat visits to Rewind Cinema.** Fire TV and Android retain a bounded artwork cache across app restarts, reuse concurrent image requests and decode images to a suitable size. Windows and Linux retain a separate bounded public-image cache. Guide data and video remain fresh.
- **Prioritize what is visible.** Fire TV and Android load visible guide-row images instead of filling the download queue with channels below the screen. Home movie cards request smaller artwork while retaining their existing layout and real content.
- **Shared VPS image caching.** The relay coalesces repeated artwork requests and caches successful image responses in a separate 128 MB cache. Studio routes, image sizes and source identifiers remain separate. Video delivery, directory freshness and moderation stay in place.
- **Live segment availability.** Fixed a mismatch where FFmpeg could delete a live segment while it was still advertised in the continuous playlist. Studio now owns cleanup for that feed and retains advertised segments under the existing storage budget.
- **Steadier remote navigation.** Fire TV restores the focused guide control after a refresh and keeps up/down movement in the same programme column. Roku preserves the selected channel/movie across home-shelf refreshes, avoids moving focus when background results arrive and fixes Down navigation through multiple Favorites rows.

Update **Studio and TV → System → Check for updates**. Available packages cover Windows, Linux, Fire TV, Android phones/TV and the Roku developer ZIP. The Roku ZIP does not imply Roku Store approval. Existing channel selections, playback presets, programming clocks, relay keys and public routes are preserved.

The shared VPS cache also helps existing clients. First-time artwork still depends on the creator's media server and network; cached visits avoid downloading the same image again. No change to the 720p / 2.5 Mbps broadcast cap or movie/live playback controls.
