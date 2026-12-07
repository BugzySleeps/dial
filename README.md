# Dial

**A survivor's desk radio for Linux. Spin the globe, and whatever city stops under the needle is what you hear.**

Dial is a 1950s pressed-steel world receiver that outlived the end of the world: faded mint enamel chipped down to
rust, a cracked porthole, a radium-green dial that flickers like a tired valve. Inside the porthole is a real 3D globe
lit by ~12,000 internet radio stations. Flick it, let it come to rest, and the nearest station tunes in, with its city,
its **local time**, the **weather there**, and whatever song it's playing.

![Dial in wasteland and mint condition](docs/hero.png)

Python + PySide6 (Qt Quick / Qt Quick 3D) + libmpv. Stations come from the community-run
[Radio Browser](https://www.radio-browser.info) directory: no account, no API key, no ads.

## What it does

**The globe is the dial.** Drag or flick it and it tunes where it stops; click any spot to tune the station nearest
there. Turn it slowly and stations **drift in and out** as the needle passes over them. The side of the Earth where
it's night right now is shaded, with its station lights glowing in the dark. Press **S** for somewhere at sunrise,
**Shift+S** for somewhere in the dead of night.

**The station log** slides down over the globe (click the dial window, or Tab). Type a call sign, a frequency or a
genre (`KEXP`, `94.5`, `jazz`), or browse:

| Hand-picked & search | Songs heard | Passport stamps |
| --- | --- | --- |
| ![Station log](docs/log.png) | ![Song log](docs/songs.png) | ![Passport stamps](docs/stamps.png) |

- **Starred**: press **F** to star what's playing (or click the margin beside any station). Stars are drawn in red pencil.
- **Genres**: 17 music genres, station types (News, Talk, Sports, Christian, Islamic & Quran, Public & Community,
  Kids, Comedy…) and ~50 **languages**. Open one to list its stations, or **light up the globe** with it: only its
  stations glow, and every spin, surprise and auto-skip stays inside that band.
- **Songs**: every title a station sends gets written down, with their clock and yours. Click one to go back to that
  station, or look it up on Spotify / YouTube.
- **Stamps**: a rubber stamp for every country you've actually listened to, out of the ~210 on the globe.

**It sits on your desk.** Press **M** for mini mode (just the glowing dial), get a desktop notification when the song
changes (toggleable), and control it like any media player: Dial speaks MPRIS, so media keys, `playerctl`, shell
widgets and [Squelch](https://github.com/BugzySleeps/squelch) can see and drive it.

![Mini mode](docs/mini.png)

Two conditions in the right-click menu: **Wasteland** (the default: rust drips under the screws, a riveted scrap patch
over a rust-through hole, a mismatched Bakelite knob, preset names on masking tape) and **Mint** (the same set,
factory fresh). Every texture is painted procedurally on first run; there are no image assets.

## Controls

| Do | To |
| --- | --- |
| Drag / flick the globe | spin it; it tunes where it stops |
| Click a spot on the globe | tune the station nearest there |
| Tuning knob: drag or scroll · click | turn the globe · surprise me |
| Volume knob: drag or scroll · click | volume · power |
| Preset key: click · hold | tune it · store the current station |
| Right-click the radio | menu: smooth tuning, song alerts, mini mode, condition, … |
| Super + drag | move it, like any window (Dial never moves on a plain drag) |

**Keys:** Tab / Enter station log · Space surprise · N another station nearby · F star · S sunrise · Shift+S night ·
M mini mode · P power · ←/→ spin · ↑/↓ volume · 1–6 presets · Shift+1–6 store · Esc close · Ctrl+Q quit

Dead streams are skipped automatically. Settings (volume, presets, stars, songs, stamps…) live in
`~/.config/dial/dial.conf`; the station directory is cached for a week in `~/.cache/dial/`.

## Install

You need Python 3.11+ (built and tested on 3.14), **libmpv** (from your distro's `mpv` package) and a desktop with OpenGL. Dial was built on
Hyprland; it's a frameless window with a see-through background, so on Hyprland give it a float rule:

```sh
git clone https://github.com/BugzySleeps/dial ~/dial
cd ~/dial
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m dial
```

Optional: a launcher and app-menu entry.

```sh
install -m755 packaging/dial-launcher.sh ~/.local/bin/dial      # set DIAL_HOME if you cloned elsewhere
install -Dm644 packaging/dial.desktop ~/.local/share/applications/dial.desktop
install -Dm644 packaging/dial.svg ~/.local/share/icons/hicolor/scalable/apps/dial.svg
```

```lua
-- Hyprland (hyprland.lua): float it, no border/shadow/blur (it draws its own cabinet and shadow)
hl.window_rule({ name = "float-dial", match = { class = "^dial$" }, float = true, center = true,
                 border_size = 0, no_shadow = true, no_blur = true })
```

(Older `hyprland.conf`: `windowrule = float, class:^(dial)$` and friends.)

## How it works

- `dial/stations.py`: the ~12,000 most-played stations with coordinates from Radio Browser; nearest-station
  lookup on the sphere, search (cached directory + the full online one), places stations that have no
  coordinates at their city or region.
- `dial/player.py`: playback through libmpv, with fades for smooth tuning, and a title cleaner for the
  creative things stations send as "now playing" (tag soup, XML blobs, HTML entities).
- `dial/radio.py`: the brain QML talks to: tuning, bands, presets, stars, song log, stamps, sunrise / night,
  weather ([Open-Meteo](https://open-meteo.com), no key), dead-stream skipping.
- `dial/genres.py`: genres, station types and languages matched against Radio Browser's free-text, many-language
  tags.
- `dial/mpris.py`, `dial/notify.py`: the media-player link and song alerts over D-Bus (via `jeepney`; optional).
- `dial/textures.py`, `dial/enamel.py`, `dial/weathering.py`: the procedural globe (Natural Earth coastlines plus
  a light per station), enamel cabinet, chrome, rust, cracked glass, masking tape, the log's coffee ring.
- `qml/`: the radio itself. `Globe.qml` is a Qt Quick 3D sphere with momentum, picking and a night-side shader.

### Dev

```sh
.venv/bin/python tools/fetch_assets.py     # rebuild assets/ from Natural Earth + GeoNames
tools/test_shot.sh out.png [secs]          # a muted copy with its own settings, screenshotted (Hyprland + grim)
#  DIAL_TUNE="lat,lon" spin there on start · DIAL_GENRE=christian open a genre · DIAL_MUTE=1 silent
#  DIAL_TEST_KEYS="wait:3000;key:Tab;type:94.5;key:Return;click:x,y"  replay input
```

## Credits

- Stations: [Radio Browser](https://www.radio-browser.info), a community directory. Dial reports plays back to it,
  as the API asks.
- Map: [Natural Earth](https://www.naturalearthdata.com) (public domain). Cities and time zones:
  [GeoNames](https://www.geonames.org) (CC BY 4.0). Weather: [Open-Meteo](https://open-meteo.com) (CC BY 4.0).
- Fonts: Yellowtail, Permanent Marker, Special Elite (Apache 2.0); Stardos Stencil, Archivo, Limelight (SIL OFL).
  Licences are in `assets/fonts/`.

Dial is an original design inspired by post-war radios and post-apocalyptic fiction in general. It isn't affiliated
with any game or studio.

## Licence

MIT. See [LICENSE](LICENSE).
