# Alpha 4.6.7 playback controls verification

28 November 2026. Public workflow 46215456470 succeeded, including Windows/Linux tests, all platform packages, publication and Discord announcement.

- Removed desktop reveals from automatic reconnects, buffer recovery and upcoming-program updates. Real pointer movement, clicks, keyboard and gamepad input still open controls; stationary/jitter events do not. Focus alone no longer prevents idle hiding.
- Android/Fire TV progress, first-frame and guide callbacks only refresh an already-visible panel. A separate idle timer closes remote controls; viewer input renews it without revealing a hidden panel. An open quality dialog holds the panel.
- Roku passive guide/program callbacks no longer reveal or refocus controls. Remote panels hide after four idle seconds and return focus to playback. Paused movies, quality dialogs and seek previews retain usable controls.
- Local Python suite: 205 tests passed, two skipped. Executed JavaScript regressions for upcoming-program/buffer recovery and pointer jitter, plus BrightScript callback/focus regressions. Roku compiler and local Android debug compilation passed.
- Physical Roku Express 3900X, OS 16.0.4: live video played through the existing VPS route. Device captures verified Select opens controls, idle hides them, background playback leaves them hidden, and Back closes them without stopping video.
- Signed public Android APK upgraded the existing emulator installation in place successfully; package manager reports version 4.6.7 / code 408. This was an install/identity check, not a physical Fire TV or phone UI pass.
- No fresh physical Linux, Fire TV or phone test was available. Their build/tests passed in CI. No fresh off-network transport test was run for this UI patch; relay and enrollment logic were not changed.
- Unauthenticated public latest-release and fallback update manifest return v4.6.7. All 17 assets are present; twelve package checksums match GitHub asset digests. Downloaded Roku ZIP passed SHA256/CRC and contains the idle-control fix. The previous-version update reader discovers 4.6.7.
- Studio code changes are limited to the version label; publishing, keys, directory registration and saved channel data are unchanged.
- Roku developer ZIP is public and installed on the owner device. A signed 4.6.7 package is in the protected signing folder. Store submission remains pending the owner's final legal declarations; update the pending Store package to 4.6.7 before submitting.
