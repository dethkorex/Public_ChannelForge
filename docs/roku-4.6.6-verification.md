# Roku 4.6.6 candidate verification

Recorded 28 November 2026. This candidate is not a public Store release.

## Verified

- Physical device: Roku Express 3900X, Roku OS 16.0.4. Its captured UI is 1280×720, scaled from the app's FHD SceneGraph layout.
- Home, guide, Rewind Cinema, movie details, Continue Watching, Favorites and System were opened with remote commands. The cassette detail screen and saved resume card were inspected in device captures.
- Live controls remained visible through a channel change. The media-player API reported playback without an error.
- A real Rewind movie started, paused, resumed and returned to its selection screen. The player advanced from approximately 3.7 to 7.0 seconds during the explicit pause/resume test. A later history capture showed the saved position at 0:46.
- A queued technical diagnostics report received HTTP 204 on the device.
- Roku compilation and the discovery/recovery regression script passed, including the new Home Back exit request assertion.
- Python: 204 tests passed, with two skipped. Directory SQLite tests passed, including number conflicts, authenticated owner checks, deletion, short outages, seven-day expiry, and preserving pre-existing claims during editing.
- Private cross-platform workflow 46198386297 passed at commit fa9a42b. Windows and Linux tests, desktop packages, signed Android/Fire TV APKs and Roku developer ZIP completed. Publishing and announcements were skipped.
- A signed Roku 4.6.6 package was generated on the device and downloaded to the owner's protected signing folder. Signing credentials are outside the repository.
- Directory deployment 431f60d9-0bde-4e45-81de-b0678e139269 adds reservation activity/expiry and owner-aware availability checks. The public creator listings remained present after deployment. Relay keys and enrollment settings were not replaced.

- Real movie seek thumbnails were verified through the owner's VPS, with distinct scene images at different offsets and physical Roku playback advancing after a seek. Frame extraction requires an active viewer lease and is bounded to one concurrent job, a short timeout and a finite cache.
- The owner's installed Studio is now 4.6.6. Directory credentials, relay key files and channel IDs matched their pre-upgrade backup. Its accepted VPS route returned 4.6.6 and all seven channels.
- A later private workflow (46203089548) passed all platform builds including the seek-thumbnail backend.

## Remaining checks / limits

- Re-run Store Static Analysis and App Behavior Analysis on the package with the required RSG 1.3 manifest and memory monitoring before submission.
- Final screenshots, signed package and movie/live deep-link test parameters were saved in the Store portal. The corrected signed package was re-uploaded after physical navigation, Home Back exit, movie seek preview, and Store mediaType=live deep-link playback checks on RSG 1.3. The replacement passed static analysis with no blocking errors. Four conditional warnings remain: pre-Home dialog beacons (no pre-Home dialog exists) and voice email/PIN keyboards (the app only uses search and optional URL entry). App Behavior Analysis is queued for the replacement.
- Normal Home Back exit was physically verified (EXIT_USER_NAV), with shutdown diagnostics HTTP 204.
- Private workflow 46204046614 passed an off-network IPv4 relay playback check from a GitHub-hosted Ubuntu runner. This establishes that network path, not every viewer network or Roku model.
- Movie queries reported zero decoded width/height, so the device API did not establish measured 720p output. Full-length playback and recovery during a deliberately interrupted remote route remain unverified in this pass.

Production 4.6.5 remains available. No 4.6.6 tag or public release was created in this pass.
