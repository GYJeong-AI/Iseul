[![English](docs/images/language-en-active.svg)](README.md) [![한국어](docs/images/language-ko-idle.svg)](README.ko.md) [![日本語](docs/images/language-ja-idle.svg)](README.ja.md) [![简体中文](docs/images/language-zh-CN-idle.svg)](README.zh-CN.md)

# <img src="resources/iseul.png" width="46" alt=""> Iseul — macOS & iOS themes for GNOME

Put your calendar, tasks and weather right on your Linux desktop. Arrange seven widgets and preview Classic or Liquid Glass before you apply changes.

[Install](#install) · [Screenshots](#screenshots) · [Build from source](#build-from-source) · [Update or remove](#update-or-remove)

![Desktop with six widgets and the dock](docs/screenshots/desktop.png)

## Install

**Linux · GNOME Shell 46–51** · The prebuilt package requires x86-64 and glibc 2.39+. Tested configurations vary. Run these commands as your desktop user, without sudo.

### 1. Download

Open [Releases](https://github.com/GYJeong-AI/Iseul/releases) and save **iseul-1.0.0-linux-x86_64.tar.xz** and **SHA256SUMS** to the same folder. Open a terminal there. If the package is unavailable, [build from source](#build-from-source) instead.

```sh
sha256sum --check --ignore-missing SHA256SUMS
```

Continue only if the checksum says **OK**. Check the diagnostic output for missing dependencies.

```sh
tar -xf iseul-1.0.0-linux-x86_64.tar.xz
cd iseul-1.0.0-linux-x86_64
./manage.py verify
./manage.py doctor
```

### 2. Install and enable

For a first install, run the commands below. To preview settings first, run `./manage.py run` and close the window before installing. **Apply** writes to your existing Next profile.

```sh
./manage.py install
./manage.py status
```

Open **Extensions → Iseul** and turn it on. If missing, save your work, log out and back in. Then open **Iseul** from the app grid. Disable Desktop Widgets v41 before switching. Keep the extracted folder for updates and removal.

## Screenshots

Select any image to view it at full size.

### Liquid Glass

| Quick settings in dark mode | Calendar and notifications in light mode |
|:---:|:---:|
| [![Quick settings in dark mode](docs/screenshots/glass-quick.png)](docs/screenshots/glass-quick.png) | [![Calendar and notifications in light mode](docs/screenshots/glass-date.png)](docs/screenshots/glass-date.png) |

### Terminal

| Ptyxis with Liquid Glass | Adjust the window and title bar opacity |
|:---:|:---:|
| [![Ptyxis with Liquid Glass](docs/screenshots/ptyxis.png)](docs/screenshots/ptyxis.png) | [![Adjust the window and title bar opacity](docs/screenshots/page-terminal.png)](docs/screenshots/page-terminal.png) |

### Widgets

| Preview your layout | Customize the calendar |
|:---:|:---:|
| [![Preview your layout](docs/screenshots/home.png)](docs/screenshots/home.png) | [![Customize the calendar](docs/screenshots/page-calendar.png)](docs/screenshots/page-calendar.png) |

### Desktop

| Position the dock | Choose a wallpaper |
|:---:|:---:|
| [![Position the dock](docs/screenshots/page-dock.png)](docs/screenshots/page-dock.png) | [![Choose a wallpaper](docs/screenshots/page-wallpaper.png)](docs/screenshots/page-wallpaper.png) |

Captured in an isolated GNOME 50.1 session with sample data.

Choose widgets in the sidebar. Hold and drag a widget title to move it. Use **Ctrl+F** to find a setting and **Ctrl+S** to apply. The dock uses Ubuntu Dock or Dash to Dock. Firefox and terminal themes are optional.

## Update or remove

Close Iseul settings and dedicated terminals, then disable Iseul. Run **one** command in the extracted folder. Use the new package for updates. Re-enable after updating or rolling back.

- Update — `./manage.py update`
- Restore previous build — `./manage.py rollback`
- Remove — `./manage.py remove`

## Build from source

Install the runtime and build dependencies below. Run the commands from the repository root, then continue at [step 2](#2-install-and-enable).

- Python 3.12, PyGObject, Pycairo, GObject Introspection, GTK 4.12+, Libadwaita 1.5+, GLib 2.76+, GdkPixbuf, PangoCairo, Soup 3
- Git, Rust, Cargo, Node.js, TypeScript (`tsc`), C, pkg-config, GLib/GIO & GStreamer 1.0 core/base headers, glib-compile-schemas, GTK 3, VTE 2.91

```sh
cargo fetch --locked --manifest-path planner/Cargo.toml
python3 -B tools/build.py
./manage.py verify
./manage.py doctor
```

## Privacy

Weather sends place searches and coordinates to Open-Meteo. The optional weekly limit uses your local Codex login. Backups are unencrypted and may contain tasks and file paths. Keep them private. [Open-Meteo](https://open-meteo.com/en/terms)

---

Guides in Korean · [User guide](docs/guide.ko.md) · [Install](docs/install.md) · [Compatibility](docs/compatibility.md) · [Test results](docs/release.md)

**Iseul 1.0.0** · [GPL-3.0-or-later](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
