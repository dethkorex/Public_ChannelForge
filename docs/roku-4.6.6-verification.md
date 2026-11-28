# Roku 4.6.6 candidate verification

Recorded 28 November 2026. This candidate is not a public Store release.

## Verified

- Physical device: Roku Express 3900X, Roku OS 16.0.4. Its captured UI is 1280×720, scaled from the app's FHD SceneGraph layout.
- Home, guide, Rewind Cinema, movie details, Continue Watching, Favorites and System were opened with remote commands. The cassette detail screen and saved resume card were inspected in device captures.
- Live controls remained visible through a channel change. The media-player API reported playback without an error.
- A real Rewind movie started, paused, resumed and returned to its selection screen. The player advanced from approximately 3.7 to 7.0 seconds during the explicit pause/resume test. A later history capture showed the saved position at 0:46.
- A queued technical diagnostics report received HTTP 204 on the device.
- Roku compilation and the discovery/recovery regression script passed, including the new Home Back exit request assertion.
- Python: 201 tests passed, with two skipped. Directory SQLite tests passed, including number conflicts, authenticated owner checks, deletion, short outages, seven-day expiry, and preserving pre-existing claims during editing.
- Private cross-platform workflow 46198386297 passed at commit fa9a42b. Windows and Linux tests, desktop packages, signed Android/Fire TV APKs and Roku developer ZIP completed. Publishing and announcements were skipped.
- A signed Roku 4.6.6 package was generated on the device and downloaded to the owner's protected signing folder. Signing credentials are outside the repository.
- Directory deployment 431f60d9-0bde-4e45-81de-b0678e139269 adds reservation activity/expiry and owner-aware availability checks. The public creator listings remained present after deployment. Relay keys and enrollment settings were not replaced.

## Outstanding

- Roku Store criteria require seek thumbnails for VOD longer than fifteen minutes. The current custom movie controls do not yet provide them. Do not describe this package as certification-ready.
- Upload the signed package and final screenshots, then run Roku Static Analysis, App Behavior Analysis and deep-link checks before Store submission.
- Verify normal Home Back exit on the physical device after the new exit handler. The regression assertion alone is not a hardware check.
- No fresh off-network viewer test ran in this candidate workflow. The connected Roku tests do not establish every network path or Roku model.
- Movie queries reported zero decoded width/height, so the device API did not establish measured 720p output. Full-length playback and recovery during a deliberately interrupted remote route remain unverified in this pass.

Production 4.6.5 remains available. No 4.6.6 tag or public release was created in this pass.
