<div align="center">

# ScreenRic

**Record your screen, your voice and your computer's sound. Edit the video in the same place.**

Free, open source, and everything stays on your machine.

[Français](README.md) · [Install](#install) · [Contribute](CONTRIBUTING.md)

![ScreenRic editor](docs/editor.png)

</div>

ScreenRic records the microphone and the computer's sound on **two separate tracks**, so you can turn
the music down without touching your voice, or clean up your mic without damaging the rest.

## Features

- **Record** the screen or a window, with mic, computer sound and a webcam bubble.
- **Stay in control** with a small floating bar: pause, resume, stop.
- **Edit**: split, delete, trim, reorder, undo. Original files are never modified.
- **Improve your voice** in one click: less background noise, more clarity, even volume.
- **Dress it up**: animated titles (24 animations), 18 ready-made styles, 110 free fonts
  (plus your own), outlines, labels, title cards, photos.
- **Connect clips**: 66 transitions, previewed exactly as they are exported.
- **Shape the sound**: music, volume and fades dragged on the timeline, microphone and PC sound edited separately.
- **Follow the beat**: finds the beats of your music and lines your cuts up with them.
- **Export** to MP4: original size, Full HD or vertical 9:16.

The interface is currently in French. Translating it is a great first contribution.

## Install

**Linux** (tested on Ubuntu 26.04, GNOME, Wayland)

```bash
git clone https://github.com/eversDevMbini280/ScreenRic.git
cd ScreenRic
./install.sh
```

**Windows and macOS**: capture is **experimental**. The code is there but has not been tried on real
machines yet, and macOS cannot record system sound without a virtual driver. Python 3.10+ required.

```bash
git clone https://github.com/eversDevMbini280/ScreenRic.git
cd ScreenRic
pip install .
python -m screenric
```

## Make it yours

The code is short, written in Python and MIT licensed. Fork it, restyle it, add your feature, publish
your own version. [CONTRIBUTING.md](CONTRIBUTING.md) covers setup and code layout.
