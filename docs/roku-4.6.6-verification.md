# Roku 4.6.6 candidate verification

Recorded 28 November 2026. The signed package has passed the automated Store gates; final legal declarations and scheduling are pending owner confirmation.

## Verified

- Physical device: Roku Express 3900X, Roku OS 16.0.4. Its captured UI is 1280Ã—720, scaled from the app's FHD SceneGraph layout.
- Home, guide, Rewind Cinema, movie details, Continue Watching, Favorites and System were opened with remote commands. The cassette detail screen and saved resume card were inspected in device captures.
- Live controls remained visible through a channel change. The media-player API reported playback without an error.
- A real Rewind movie started, paused, resumed and returned to its selection screen. The player advanced from approximately 3.7 to 7.0 seconds during the explicit pause/resume test. A later history capture showed the saved position at 0:46.
- A queued technical diagnostics report received HTTP 204 on the device.
- Roku compilation and the discovery/recovery regression script passed, including the new Home Back exit request assertion.
- Python: 204 tests passed, with two skipped. Directory SQLite tests passed, including number conflicts, authenticated owner checks, deletion, short outages, seven-day expiry, and preserving pre-existing claims during editing.
- Private cross-platform workflow 46198386297 passed at commit fa9a42b. Windows and Linux tests, desktop packages, signed Android/Fire TV APKs and Roku developer ZIP completed. Publishing and announcements were skipped.
- A signed Roku 4.6.6 package was generated on the device and downloaded to the owner's protected signing folder. Signing credentials are outside the repository.
- A movie from the owner's primary Plex server played on the physical Roku for more than five minutes; every sampled position advanced, with no sampled error, app exit or screensaver takeover. The separate shared Plex test source returned HTTP 503 upstream and is not used as the review example.
- Directory deployment 431f60d9-0bde-4e45-81de-b0678e139269 adds reservation activity/expiry and owner-aware availability checks. The public creator listings remained present after deployment. Relay keys and enrollment settings were not replaced.

- Real movie seek thumbnails were verified through the owner's VPS, with distinct scene images at different offsets and physical Roku playback advancing after a seek. Frame extraction requires an active viewer lease and is bounded to one concurrent job, a short timeout and a finite cache.
- The owner's installed Studio is now 4.6.6. Directory credentials, relay key files and channel IDs matched their pre-upgrade backup. Its accepted VPS route returned 4.6.6 and all seven channels.
- A later private workflow (46203089548) passed all platform builds including the seek-thumbnail backend. Final private workflow 46206007034 passed Windows/Linux tests, all platform packages, Roku compilation and the off-network IPv4 relay check at commit 1a96ea8.

## Remaining checks / limits

- Final RSG 1.3 package passed Static Analysis without blocking errors. App Behavior Analysis passed all four checks (launch, deep linking, content playback performance and screensaver policy) on Roku Ultra 4640X / OS 16.0.4.00853.
- Final screenshots, signed package and movie/live deep-link test parameters were saved in the Store portal. The corrected signed package was re-uploaded after physical navigation, Home Back exit, movie seek preview, and Store mediaType=live deep-link playback checks on RSG 1.3. The replacement passed static analysis with no blocking errors. Four conditional warnings remain: pre-Home dialog beacons (no pre-Home dialog exists) and voice email/PIN keyboards (the app only uses search and optional URL entry). App Behavior Analysis completed with four passes. The review movie was changed to an owner-hosted title after the originally selected shared Plex source returned HTTP 503; the package did not change.
- Normal Home Back exit was physically verified (EXIT_USER_NAV), with shutdown diagnostics HTTP 204.
- Private workflow 46204046614 passed an off-network IPv4 relay playback check from a GitHub-hosted Ubuntu runner. This establishes that network path, not every viewer network or Roku model.
- No fresh 4.6.6 Fire TV hardware pass or physical Linux desktop pass was completed here; those packages passed the build/test workflow. The physical Roku checks and cloud Roku analysis do not cover every supported model.
- Movie queries reported zero decoded width/height, so the device API did not establish measured 720p output. Full-length playback and recovery during a deliberately interrupted remote route remain unverified in this pass.

Roku publication is prepared for the earliest portal slot: 1 December 2026, 10:00 Pacific / 14:00 Atlantic. Submission requires owner confirmation of Roku’s final legal declarations. Public 4.6.6 was published by successful workflow 46207185974. The unauthenticated latest-release endpoint and fallback manifest both return v4.6.6. All 17 assets are present; twelve package checksums match GitHub asset digests, and the downloaded Roku ZIP passes SHA256/CRC and contains the current manifest, icon and live deep-link fix. Discord announcement job succeeded. The existing 4.6.5 update reader discovers v4.6.6; the installed Studio reports current/latest 4.6.6.
