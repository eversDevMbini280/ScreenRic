<div align="center">

<img src="docs/splash.png" width="400" alt="ScreenRic splash screen, by MUPUNU InformatiX">

# ScreenRic

**Record your screen with all of its sound. Edit the video in the same window.**

Free, open source, light, and everything stays on your computer.

[Why it exists](#why-it-exists) · [Features](#what-you-can-do) · [Install](#install) · [How it works](#how-it-works) · [Join in](#join-in) · [Français](README.fr.md)

![Editing a title in ScreenRic](docs/editor.png)

</div>

## Why it exists

ScreenRic was born out of frustration. On Ubuntu, I would record my screen, play the video back, and
the sound was gone. The demo was there, my explanation was not.

So I built the recorder I wanted: one that **keeps the sound**, both my voice and what the computer is
playing, and lets me finish the video without opening a second, heavier program.

**The goal:** press record, talk, stop, tidy up, share. On an ordinary computer, with no account, no
watermark and no upload.

## What you can do

### Record exactly what you need

The whole screen, one window, or **just the area you draw**. Move it, resize it, or lock it to 16:9,
9:16 or a square. Your microphone and the computer's sound go to **two separate tracks**, so you can turn
the music down without touching your voice.

![Drawing the area to record](docs/region.png)

A small floating bar lets you pause, resume and stop. A webcam bubble can sit on top of the picture.

### Edit without leaving

- **Cut** with split, trim, delete, reorder and undo. Your original recording is never modified.
- **Keep only your voice**: one switch removes the fan, the street and the keyboard behind you, then evens out
  the volume. It cleans the microphone track; the computer's sound is left alone.
- **Add titles** with 27 animations, 44 text styles, 31 ready-made labels, 14 interview banners (lower thirds), gradients and 110 free fonts, plus your own. Drag them anywhere on the video.
- **Add** music, photos, title cards and other videos.
- **Shape the sound** by dragging volume and fades straight on the timeline.
- **Export** to MP4 in the original size, Full HD or vertical 9:16, as sharp or as light as you like.
- **Compress** any video or picture of your computer: pick one of three levels, see the expected size first, and
  get a lighter copy. The original is never touched.

### Voice-over: type a text, it is read aloud

- **With your own voice**, cloned from a short sample, or with one of four ready-made voices.
- **Paste a script**: it is read in one go, and each sentence can show on screen while it is said.
- **Or read the texts already on the video**, each one when it appears. A text stays on screen until its
  reading ends.
- **Change its speed, its tone and its intonation** at once, even after the reading: a flat voice comes alive.
- **Hear the beginning while the rest is prepared**: with a long text, the first sentences are ready early, and the
  time left is shown.

The voice-over lands on the timeline like any other sound, with its own volume and fades.

![The voice-over page](docs/voice.png)

Everything is part of ScreenRic: there is no other program to install and no account. The voice stays on
your computer.

- **At the first start**, ScreenRic downloads the voice model and the voice cleaner by itself (about 700 MB,
  once). You can record and edit meanwhile. After that it works offline.
- **It works without a graphics card.** On Linux and Windows computers with 4 processor cores, each second
  of speech took between 5 and 18 seconds to make in our tests; on a virtual Mac, close to a minute.
- **No commercial use of the voice-over**, cloned or ready-made: the voice model, [OmniVoice](https://huggingface.co/k2-fsa/OmniVoice),
  is under CC BY-NC, and its audio part follows the Boson Higgs Audio 2 and Meta Llama 3 licences. This does
  not concern the rest of ScreenRic.
- Only clone your own voice, or the voice of someone who agreed.

### Cut to the beat

ScreenRic finds the beats in your music, shows them as dots, and lines your cuts up with them.

![Cuts lined up with the beats of the music](docs/beat.png)

### 66 transitions

The preview and the exported video are drawn by the same code, so you get what you saw.

![The 66 transitions](docs/transitions.jpg)

### Find your videos again

![The home screen, with recording choices and saved videos](docs/home.png)

## Which systems does it run on?

ScreenRic is built and used on **Ubuntu 26.04** (GNOME, Wayland). The Windows and macOS code is written,
but **nobody has recorded with it on a real machine yet**. If you have one, trying it is the most useful
thing you can do for this project.

| | Linux | Windows | macOS |
|---|---|---|---|
| Whole screen | Yes | Needs testing | Needs testing |
| Chosen area | Yes | Needs testing | Needs testing |
| One window | Yes | Not yet | Not yet |
| Microphone | Yes | Needs testing | Needs testing |
| Computer sound | Yes | Needs testing | No (needs a virtual audio driver) |
| Editing and export | Yes | Needs testing | Needs testing |

The interface is in French for now. Translating it is a great first contribution.

## Install

**Ubuntu 26.04**

Download [ScreenRic-Ubuntu.deb](https://github.com/eversDevMbini280/ScreenRic/releases/latest/download/ScreenRic-Ubuntu.deb)
and open it with the App Center, or run this in the folder where you saved it:

```bash
sudo apt install ./ScreenRic-Ubuntu.deb
```

**Linux, from the source**

```bash
git clone https://github.com/eversDevMbini280/ScreenRic.git
cd ScreenRic
./install.sh
```

ScreenRic then shows up in your applications. If a system package is missing, the script prints the
command that installs it (for Ubuntu and Debian). To remove the app, run `./install.sh --remove`; your
videos stay where they are.

**Windows and macOS** (test versions)

- Windows 10 or 11: [ScreenRic-Windows.exe](https://github.com/eversDevMbini280/ScreenRic/releases/latest/download/ScreenRic-Windows.exe). If Windows warns you, click "More info", then "Run anyway".
- Mac with an Apple chip: [ScreenRic-Mac-Apple.dmg](https://github.com/eversDevMbini280/ScreenRic/releases/latest/download/ScreenRic-Mac-Apple.dmg). With an Intel chip:
  [ScreenRic-Mac-Intel.dmg](https://github.com/eversDevMbini280/ScreenRic/releases/latest/download/ScreenRic-Mac-Intel.dmg). Open it once, then allow it in System Settings, Privacy & Security.

ScreenRic looks for a new version on GitHub when it starts, and shows an update button when there is one. Nothing about you is sent.

Or from the source, with Python 3.10 or newer:

```bash
git clone https://github.com/eversDevMbini280/ScreenRic.git
cd ScreenRic
pip install .
python -m screenric
```

## How it works

```mermaid
flowchart LR
  S[Screen, window or area] --> R[Recorder]
  M[Microphone] --> R
  P[Computer sound] --> R
  R --> F[Original file, separate tracks]
  F --> E[Editor and live preview]
  E --> X[MP4]
```

1. **Capture.** On GNOME, ScreenRic records the screen directly through PipeWire and GStreamer. For a
   single window, and on other Linux desktops, the system asks what you want to share first. On Windows
   and macOS, FFmpeg does the job.
2. **Edit.** The project only stores your decisions (cuts, titles, volumes). It never rewrites the recording.
3. **Mix.** One audio mixer serves both the preview and the export.
4. **Export.** FFmpeg writes the final MP4.

It is written in Python with [Qt](https://doc.qt.io/qtforpython/), [FFmpeg](https://ffmpeg.org/),
[GStreamer](https://gstreamer.freedesktop.org/), [PipeWire](https://pipewire.org/) and NumPy.

## Good to know

- On Linux, a full-screen recording also shows the floating bar. It fades when you are not using it.
  When you record an area, the bar sits outside it if there is room.
- When you record a single window, the webcam bubble is not in the video.
- Recording stops by itself when only 1 GB of disk space is left.

| Key | In the editor |
|---|---|
| `Space` | Play or pause |
| `S` | Split at the playhead |
| `Delete` | Delete the selection |
| `←` `→` | One frame back or forward (`Shift`: one second) |
| `Ctrl` + wheel | Zoom the timeline |
| `Ctrl+Z` / `Ctrl+Shift+Z` | Undo / redo |
| `F11` | Full screen |

## Join in

If your screen recorder has ever let you down, you already know what this project is about. You do not
need to be an expert, and you do not need to write code.

- **Have Windows or a Mac?** Record ten seconds and [tell us what happened](https://github.com/eversDevMbini280/ScreenRic/issues). Even "it crashed" helps.
- **Speak another language?** Help translate the interface.
- **Design things?** Suggest a title style, an animation or a transition.
- **Write Python?** Pick something below, or bring your own idea.

Open work:

- [ ] Try and fix recording on Windows and macOS
- [ ] English interface, then other languages
- [ ] Automatic captions, computed on your own machine
- [ ] Lower the music automatically while you speak
- [ ] Zoom, speed and picture-in-picture
- [ ] Ready-to-use packages (Flatpak, .exe, .dmg)

[CONTRIBUTING.md](CONTRIBUTING.md) gets you running in a few commands. Prefer to go your own way? Fork it,
restyle it and publish your version. A star helps other people find the project.

## Credits

Developed by **MUPUNU InformatiX**, with help from [Claude](https://claude.com/claude-code), Anthropic's AI
assistant. The code is under the [MIT licence](LICENSE). The bundled fonts keep
their own free licences, stored next to them in [screenric/fonts](screenric/fonts). The voice cleaner is
[DeepFilterNet](https://github.com/Rikorose/DeepFilterNet) (MIT or Apache-2.0), downloaded from its own page
at the first start. The voice-over uses [omnivoice.cpp](https://github.com/ServeurpersoCom/omnivoice.cpp) (MIT);
its four ready-made voices were invented by the OmniVoice model and belong to nobody.
