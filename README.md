# ChannelForge

ChannelForge TV lets you watch live community channels and movies in Rewind Cinema.
ChannelForge Studio lets you build and share your own channels on Windows and Linux.

[Download the latest release](https://github.com/dethkorex/Public_ChannelForge/releases/latest)

Existing Windows and Linux installations can use **System → Check for updates**.
Install the Android or Fire TV APK over your existing official installation to keep your data.
Roku Store installations receive updates through Roku.

[Manual Roku developer sideload](https://github.com/dethkorex/Public_ChannelForge/releases/tag/roku-v5.0.0-sideload)

## Linux installation

Download an application package from the release's **Assets** list. GitHub's
**Source code (zip)**, **Source code (tar.gz)**, and repository **Code → Download ZIP**
are not installers and do not contain the compiled Studio and TV runtimes.
The private source repository is not required or accessed during installation.

### Arch Linux and Omarchy

If an extracted-archive reinstall left the application files missing, download
the [5.2.10 Linux repair installer](https://github.com/dethkorex/Public_ChannelForge/releases/download/v5.2.10/ChannelForge-Linux-Install-Repair-5.2.10-r2.sh)
and run it as your normal desktop user:

```bash
bash "$HOME/Downloads/ChannelForge-Linux-Install-Repair-5.2.10-r2.sh"
```

This downloads and checksum-verifies the complete public application archive,
uses Downloads instead of the system temporary folder, repairs stale removed-app markers on a fresh installation, and verifies both
installed runtimes. Saved profiles and media are retained. The original 5.2.10
packages are unchanged; this is a separate repair installer.

Download `public-channelforge-5.2.10-1-any.pkg.tar.zst` from the
[5.2.10 release](https://github.com/dethkorex/Public_ChannelForge/releases/tag/v5.2.10).
Keep this package intact; do not extract it. In a terminal, run:

```bash
sudo pacman -U "$HOME/Downloads/public-channelforge-5.2.10-1-any.pkg.tar.zst"
channelforge-tv
```

Change the download path if your browser saved the file elsewhere. The package
installs both apps under `/opt/public-channelforge` and adds their app-menu entries.
Launch Studio with `public-channelforge`. ChannelForge is downloaded from the
official release, not installed by searching for it with `pacman -S`.

### Linux archive installation

Download `ChannelForge-5.2.10-linux-x64.tar.gz` from the release's **Assets** list.
Extract the complete archive, including `assets/runtime`, then open a terminal
inside the extracted `ChannelForge` folder and run as your normal desktop user:

```bash
bash install.sh
"$HOME/.local/bin/channelforge-tv"
```

The installer requests sudo only when installing system dependencies. By default,
the archive installs the apps into `~/.local/share/public-channelforge/app`
(or the equivalent under your configured `XDG_DATA_HOME`). Both compiled files,
`assets/runtime/studio.bin` and `assets/runtime/tv.bin`, must exist there.
Launch Studio with `"$HOME/.local/bin/public-channelforge"`. These full command
paths also work when `~/.local/bin` has not yet been added to your shell's PATH.
Use the app-menu entries for normal desktop launch.

If installation fails, copy the exact terminal error, including the missing
filename or dependency name. Do not delete saved channels or connections to
troubleshoot missing application files.

## Ownership and reuse


**ChannelForge is proprietary software. All rights reserved.**

You may download, install and use the official applications. You may customize
your own channels, settings and artwork using the supported features.

Without the creator's prior written permission, you may not:

- Redistribute, upload, mirror, repackage or sell the app, including unmodified copies.
- Modify the app or its source code, publish derivatives, or reuse its original code or artwork in another project.
- Remove copyright notices, claim the app or its branding as your own, or present an unofficial build as endorsed by the creator.

Unauthorized copying, modification, redistribution or sale may result in takedown
requests and legal action by the creator. Share links to the official downloads
instead of re-uploading application packages. Request written permission from
[the creator](https://github.com/dethkorex) before other uses.

See [LICENSE](LICENSE) for the full terms and [NOTICE](NOTICE) for historical
notices. Earlier license grants, separate third-party licenses and rights under
applicable law remain in effect.
