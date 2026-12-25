[![English](docs/images/language-en-active.svg)](README.md) [![한국어](docs/images/language-ko-idle.svg)](README.ko.md) [![日本語](docs/images/language-ja-idle.svg)](README.ja.md) [![简体中文](docs/images/language-zh-CN-idle.svg)](README.zh-CN.md)

# <img src="resources/iseul.png" width="46" alt=""> Iseul — macOS & iOS themes for GNOME

Put your calendar, tasks and weather right on your Linux desktop. Arrange seven widgets and preview Classic or Liquid Glass before you apply changes.

[Install](#install) · [Screenshots](#screenshots) · [Build from source](#build-from-source) · [Update or remove](#update-or-remove)

![Desktop with six widgets and the dock](docs/screenshots/desktop.png)

## Install

**Linux · GNOME Shell 46–51** · The prebuilt package requires x86-64 and glibc 2.39+. Run these commands as your desktop user, without sudo.

**Quick install** · Use the Linux release archive with GNOME Shell and system Python 3.10+ already installed. GitHub’s source ZIP must be built first. Run the installer as your own user.

### 1. Download

Open [Releases](https://github.com/GYJeong-AI/Iseul/releases) and save **iseul-1.0.0-linux-x86_64.tar.xz** and **SHA256SUMS** to the same folder. Open a terminal there. If the package is unavailable, [build from source](#build-from-source) instead.

```sh
sha256sum --check --ignore-missing SHA256SUMS
```

Once the archive passes the checksum check, extract it and check your system.

```sh
tar -xf iseul-1.0.0-linux-x86_64.tar.xz
cd iseul-1.0.0-linux-x86_64
```

### 2. Install and enable

Close Iseul settings and any dedicated terminals. Run the command below from the extracted folder. It detects a new install or update, checks dependencies and shows the plan. Enter **y** to proceed or press Enter to cancel.

```sh
./install.py
```

Ubuntu, Debian, Fedora and Arch Linux support automatic dependency installation. Only missing packages use sudo. Your package manager may ask for confirmation again. Other distributions require manual dependency installation. Use `./install.py check` to inspect the plan or `./install.py --media` to include common GStreamer plugins.

Open **Extensions → Iseul** and turn it on. If missing, save your work, log out and back in. Then open **Iseul** from the app grid. Disable Desktop Widgets v41 before switching. Keep the extracted folder for updates and removal.

## Screenshots

Select any image to view it at full size.

Captured in an isolated GNOME 50.1 session with sample data.

### 1. Classic and Liquid Glass

Compare both themes on the same layout. Either theme works in light or dark mode.

| Classic | Liquid Glass |
|:---:|:---:|
| [![Classic](docs/screenshots/classic.png)](docs/screenshots/classic.png) | [![Liquid Glass](docs/screenshots/home.png)](docs/screenshots/home.png) |

### 2. Seven desktop widgets

Pick from Calendar, Tasks, Weather, Storage, Favorites, Network and Music. Hold and drag a title to move a widget, or use the layout editor.

| Calendar settings | Music controls |
|:---:|:---:|
| [![Calendar settings](docs/screenshots/page-calendar.png)](docs/screenshots/page-calendar.png) | [![Music controls](docs/screenshots/page-music.png)](docs/screenshots/page-music.png) |

### 3. Live system stats

Track CPU, RAM, GPU and VRAM usage in the top bar. GPU readings depend on your hardware and driver. You can also show your remaining weekly GPT quota. This option is off by default. The 75% in the first screenshot is an example. The network widget shows transfer speeds.

| Top bar settings | Network widget |
|:---:|:---:|
| [![Top bar settings](docs/screenshots/page-topbar.png)](docs/screenshots/page-topbar.png) | [![Network widget](docs/screenshots/page-network.png)](docs/screenshots/page-network.png) |

### 4. Dock, quick settings and notifications

Adjust the existing Ubuntu Dock or Dash to Dock. Iseul also applies your theme to quick settings, the calendar and notification banners.

| Dock placement | Quick settings |
|:---:|:---:|
| [![Dock placement](docs/screenshots/page-dock.png)](docs/screenshots/page-dock.png) | [![Quick settings](docs/screenshots/glass-quick.png)](docs/screenshots/glass-quick.png) |

[View the calendar and notification panel](docs/screenshots/glass-date.png)

### 5. Firefox themes

Choose Opaque, Translucent or Glass for each profile. Close Firefox before applying or restoring the theme, then reopen it. Background blur depends on the compositor.

| Firefox with Glass | Profile settings |
|:---:|:---:|
| [![Firefox with Glass](docs/screenshots/firefox-browser.png)](docs/screenshots/firefox-browser.png) | [![Profile settings](docs/screenshots/firefox-glass.png)](docs/screenshots/firefox-glass.png) |

### 6. Terminal themes

Adjust window and title bar transparency independently in supported GNOME Terminal and Ptyxis profiles. Terminal integration is optional.

| Ptyxis with Liquid Glass | Window and title bar |
|:---:|:---:|
| [![Ptyxis with Liquid Glass](docs/screenshots/ptyxis.png)](docs/screenshots/ptyxis.png) | [![Window and title bar](docs/screenshots/page-terminal.png)](docs/screenshots/page-terminal.png) |

### 7. Photos, GIFs and video

Choose a still or animated background and preview its framing. Video playback requires GStreamer and a decoder for the file format.

| Photo positioning | Video playback test |
|:---:|:---:|
| [![Photo positioning](docs/screenshots/page-wallpaper.png)](docs/screenshots/page-wallpaper.png) | [![Video playback test](docs/screenshots/playing.png)](docs/screenshots/playing.png) |

### 8. Live preview and backups

Preview shared settings, then adjust individual widgets. Use Ctrl+F to search and Ctrl+S to apply. Back up your settings before a major change.

| Shared appearance | Data settings |
|:---:|:---:|
| [![Shared appearance](docs/screenshots/shared.png)](docs/screenshots/shared.png) | [![Data settings](docs/screenshots/data-page.png)](docs/screenshots/data-page.png) |

## Update or remove

Close Iseul settings and dedicated terminals. Run one command from the extracted folder. Use the new package for updates. The installer pauses Iseul if active. Removing it keeps your settings, data and system packages.

- Update — `./install.py update`
- Restore previous build — `./install.py rollback`
- Remove — `./install.py remove`
- Finish or undo an interrupted operation — `./install.py recover`

## Build from source

Install the runtime and build dependencies below. Run the commands from the repository root, then continue at [step 2](#2-install-and-enable).

- Python 3.12, PyGObject, Pycairo, GObject Introspection, GTK 4.12+, Libadwaita 1.5+, GLib 2.76+, GdkPixbuf, PangoCairo, Soup 3
- Git, Rust, Cargo, Node.js, TypeScript (`tsc`), C, pkg-config, GLib/GIO & GStreamer 1.0 core/base headers, glib-compile-schemas, GTK 3, VTE 2.91

```sh
cargo fetch --locked --manifest-path planner/Cargo.toml
python3 -B tools/build.py
```

## Privacy

Weather sends place searches and coordinates to Open-Meteo. If you turn on the GPT quota display, Iseul checks your remaining allowance through your local Codex CLI session. Backups are unencrypted and may contain tasks and file paths. Keep them private. [Open-Meteo](https://open-meteo.com/en/terms)

---

Guides in Korean · [User guide](docs/guide.ko.md) · [Install](docs/install.md) · [Compatibility](docs/compatibility.md) · [Test results](docs/release.md)

**Iseul 1.0.0** · [GPL-3.0-or-later](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
