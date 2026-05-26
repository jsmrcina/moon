# Sun / Earth / Moon Phase Simulator

A small interactive 2D model (top-down view) showing the Sun, Earth, and Moon,
and how the Moon's phase changes as it orbits the Earth.

## Setup

```bash
pip install -r requirements.txt
python moon_phases.py
```

## Publishing to the web (pygbag + itch.io)

The game is already pygbag-ready (`main.py` is the async entry point). To
rebuild the web bundle:

```bash
pip install pygbag
# Build runs from the `moon-phases/` source folder so it doesn't ingest the
# .venv. Output ends up in moon-phases/build/web/.
python -m pygbag --build --ume_block 0 --width 1280 --height 720 moon-phases
```

Then zip the four files in `moon-phases/build/web/` (`index.html`,
`favicon.png`, `moon-phases.apk`, `moon-phases.tar.gz`) and upload as an
HTML5 game on itch.io:

1. itch.io → *Upload new project*
2. Kind of project: **HTML**
3. Upload the zip and tick **"This file will be played in the browser"**
4. Set viewport to **1280 × 720** (the game's window size) and enable fullscreen
5. Make sure **SharedArrayBuffer support is OFF** — itch's COEP header otherwise
   blocks the pygame-web CDN and the game won't load
6. Save & publish — share the URL

A pre-built `moon-phases-itch.zip` is generated next to this README.

## Controls

- **Left / Right arrows** — rotate the Moon around the Earth
- **A / D** — move the viewer around Earth's surface (the red triangle)
- **Mouse drag** — grab the Moon *or* the viewer and drag to reposition
- **Space** — toggle auto-orbit animation (Moon orbits Earth)
- **E** — toggle auto-spin of the Earth (viewer rotates, Moon fixed)
- **C** — toggle eclipse rendering on / off (off by default; HUD shows state)
- **M** — toggle **month simulation**: ~29.5 days compressed into 60 s of real
  time, with both the Moon orbiting and the Earth spinning (so the viewer
  whirls through ~29 day/night cycles while the Moon makes one full lap)
- **+ / -** — change auto-orbit / auto-spin / month-sim speed
- **R** — reset
- **Esc** — quit

The sky panel (bottom right) shows what the viewer sees overhead: the Sun and
Moon at their correct altitudes above the local horizon. The Moon is rendered
with the current phase; during a lunar eclipse it goes blood-red; during a
solar eclipse a dark disk slides over the Sun (with a corona ring at totality).
Eclipse detection and shadow cones can be toggled off with **C** for an
uncluttered phase-only view.

Earth is drawn with a meridian line and an irregular polar ice cap so its
rotation is obvious during auto-spin or the month simulation. The Sun's glow
rings gently pulse at different periods for a bit of visual life.

## How it works

The Sun sits far to the left and lights any body from that direction. For the
Moon, half its surface is always lit (the side facing the Sun). The fraction
of that lit side visible from Earth depends on the Sun–Earth–Moon angle:

- Moon between Earth and Sun → **New Moon** (and a solar eclipse along the
  Moon's umbra path on Earth)
- Moon opposite the Sun from Earth → **Full Moon** (and a lunar eclipse when
  the Moon enters Earth's umbra)
- 90° positions → **First / Last Quarter**

Earth and Moon each cast a dark umbra cone (drawn behind them) plus a fainter
penumbra. A solar eclipse is detected by computing the apparent angular sizes
of the Sun and Moon from the viewer's location and their angular separation;
a lunar eclipse is detected by checking whether the Moon's center is inside
Earth's umbra. The viewer also has a local "day / night" and "moon up / down"
state based on whether the Sun and Moon are above the local horizon.

Note: In reality the Moon's orbit is tilted ~5° from the ecliptic, so eclipses
only happen during the few alignments per year when the Sun, Earth and Moon
are nearly colinear. In this simplified 2D coplanar model every new moon
*does* produce a solar eclipse path on Earth and every full moon produces a
lunar eclipse — useful for visualizing the geometry, but not how often
eclipses really occur.
