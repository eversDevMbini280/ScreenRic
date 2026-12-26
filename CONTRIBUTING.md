# Contributing to ScreenRic

Everything counts: code, a test on your machine, a translation, an idea, a design.
Issues and pull requests are welcome in English or French. *Le français est le bienvenu.*

## Run the project

**Linux** (the capture code needs the system's Python, PyGObject and GStreamer)

```bash
sudo apt install python3-gi python3-venv gir1.2-gstreamer-1.0 gstreamer1.0-pipewire gstreamer1.0-plugins-good gstreamer1.0-plugins-bad gstreamer1.0-plugins-ugly
git clone https://github.com/eversDevMbini280/ScreenRic.git
cd ScreenRic
/usr/bin/python3 -m venv --system-site-packages .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/python -s -m screenric
```

**Windows and macOS**

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS: source .venv/bin/activate
pip install -e ".[dev]"
python -m screenric
```

The voice-over also needs its engine, built once with git, cmake and a C++ compiler (on Windows, from Git Bash):

```bash
packaging/build-engine.sh
```

## Test

```bash
python -m pytest
```

The tests create their own videos. They never record your screen or your microphone. They use a fake voice
engine; `python packaging/try-voice.py some-folder` tries the real one.

## Reporting a test on Windows or macOS

Tell us your system version, what you tried (whole screen or area, microphone, computer sound), what you
got, and any message printed by `python -m screenric`.

## Where things are

| File | Role |
|---|---|
| `screenric/project.py` | The edit: clips, titles, sounds, undo |
| `screenric/audio.py`, `beats.py` | Voice clean-up, mixing, beat detection |
| `screenric/denoise.py` | Keeps only the voice, through DeepFilterNet |
| `screenric/voice.py` | Voice-over with a cloned or ready-made voice, and when each sentence is said |
| `screenric/extras.py`, `ui/download.py` | The big files ScreenRic downloads by itself at the first start |
| `screenric/titles.py`, `transitions.py` | Title animations and transitions, for preview and export |
| `screenric/export.py` | The final MP4 |
| `screenric/compress.py` | A lighter copy of any video or picture |
| `screenric/capture/linux.py` | Recording through the desktop portal, PipeWire and GStreamer |
| `screenric/capture/generic.py` | Recording on Windows and macOS, needs real-world testing |
| `screenric/ui/` | Home, area selection, floating bar, editor, timeline |
| `specs/` | What the app must do, and why (in French) |

Comments in the code are in French. English ones are fine too.

## Propose a change

1. Fork the project and create a branch.
2. Keep one topic per pull request, with a test when behaviour changes.
3. For a big idea, open an issue first so we can talk before you spend time on it.

Two principles: **stay light** (a 2015 computer with 8 GB of memory should cope) and **stay local**
(no account, no data sent anywhere).
