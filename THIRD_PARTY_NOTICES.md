# Third-party components and assets

Iseul (formerly Desktop Widgets Next) is distributed under GPL-3.0-or-later. See LICENSE.
Selected platform adapters, symbols, palette data and migration schemas
were derived from the local Desktop Widgets v41 project under the same
license. Original project and user configuration are separate.

- GNOME Shell, Mutter, GJS, GTK, Libadwaita, GStreamer and GdkPixbuf are system
  dependencies, not bundled binaries. Their respective upstream licenses apply.
- Most symbolic icons come from the installed system icon theme. The former application
  icon in resources/icon.svg is an original drawing for Next. The Control
  Centre and Trash symbols in platform/app/icons are local project artwork.
  No Apple artwork is included. The coast image in resources/shore.png is
  an AI-generated demonstration image created for this project. It contains
  no user wallpaper or captured personal desktop.
- Ubuntu Dock / Dash-to-Dock is an optional installed system extension. Its code
  is not bundled or replaced. Desktop Widgets only themes its existing actors.
- The Ptyxis theme keeps the ANSI colors from Ptyxis's bundled Ubuntu palette.
  Its palette file is adapted from the Ptyxis 50.1 system package.
- The glass design is inspired by translucent materials. It does not contain
  Apple renderer code, screenshots, logos, or fonts.
- No font files are distributed or installed. Existing user-installed fonts,
  including Allura, remain selectable and retain their original licenses.
  Allura is available under SIL OFL 1.1 from https://github.com/googlefonts/allura.
  An update does not remove user fonts.
- Plasma, Cinnamon, Xfce, Genmon, NVML, the terminal applications and the
  GStreamer plugins are optional components from the installed system.
- Test media uses local patterns and GStreamer videotestsrc. The published
  demonstration captures are separate from the installable packages and
  depict sample data. Distribution test images are not redistributed.

GNOME API implementations referenced during development:
https://github.com/GNOME/gnome-shell/tree/46.0
https://github.com/GNOME/mutter/tree/46.2

Live glass uses the installed Mutter/Clutter/Cogl framebuffer and effect APIs;
rendering references include `src/shell-blur-effect.c` in GNOME Shell and
`clutter/clutter/clutter-offscreen-effect.c` in Mutter.

- Weather and location search use Open-Meteo's HTTPS Forecast and Geocoding APIs.
  No forecast dataset is bundled. Fetched weather data is attributed to
  Open-Meteo under CC BY 4.0: https://open-meteo.com/ and
  https://creativecommons.org/licenses/by/4.0/. The public API is for
  non-commercial use. Service terms are at https://open-meteo.com/en/terms.
  The widget and settings page display attribution.
- libsoup 3 is a system dependency used for asynchronous HTTPS requests.
- dw-tasks uses Rust Serde, serde_json, Chrono and libc. Locked dependencies
  and their license notices are listed in planner/Cargo.lock and
  planner/NOTICES.txt (installed as dw-tasks-LICENSES.txt).

## Aurora Firefox

The optional Firefox integration includes the Aurora Firefox 0.2.2-beta.1
CSS, icons and an adapted local transaction engine. Copyright (c) 2026
Aurora Firefox contributors. Distributed under the MIT license reproduced
in platform/firefox/LICENSE.txt. Upstream https://github.com/GYJeong-AI/aurora-firefox
The Iseul adapter checks the profile lock and does not copy prefs.js.
This is an independent integration. Firefox is a Mozilla product.

## Application icon

The Iseul icon was supplied by the project owner for this application.
It is stored as the original 1254 by 1254 RGBA PNG in resources/iseul.png.
