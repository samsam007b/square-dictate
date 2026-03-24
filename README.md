<div align="center">

# Square Dictate

**Free, offline voice dictation for macOS — no cloud, no subscription.**

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)]()
[![Apple Silicon](https://img.shields.io/badge/Apple%20Silicon-required-black.svg)]()
[![100% Offline](https://img.shields.io/badge/100%25-offline-brightgreen.svg)]()
[![By SQWR Studio](https://img.shields.io/badge/by-SQWR%20Studio-black.svg)](https://sqwr.be)

<sub>Designed and maintained by <a href="https://sqwr.be"><strong>SQWR Studio</strong></a> — Branding & Web · <a href="https://sqwr.be">sqwr.be</a> · <a href="mailto:studio@sqwr.be">studio@sqwr.be</a></sub>

</div>

---

A free alternative to Wispr Flow and Superwhisper. Dictate anywhere, transcription runs entirely on your Mac — zero network requests, zero subscription, zero telemetry.

```
Wispr Flow / Superwhisper   ████████████░░░░░░   $12–$18/month, cloud
Square Dictate              █████████████████░   $0/month, 100% local
```

> **Hold Right Option → speak → release → text is pasted at your cursor.**

---

## Features

- **Hold-to-dictate** — hold Right Option (⌥), speak, release to transcribe and paste
- **Toggle mode** — double-tap Right Option for hands-free mode
- **Secondary language** — Left Option uses your secondary language
- **Auto-chunk** — every 90 seconds during long recordings, pastes automatically without interrupting
- **Import audio** — drag or import a `.wav`, `.mp3`, `.m4a`, `.flac` and transcribe it
- **Dashboard** — menubar app with history, custom word dictionary, and settings
- **Custom replacements** — define word substitutions applied after every transcription
- **Silence trimming** — energy-based VAD removes silence before sending to Whisper

---

## Requirements

| | |
|---|---|
| **OS** | macOS 13+ |
| **Chip** | Apple Silicon (M1/M2/M3/M4) — MLX requires ARM |
| **Python** | 3.11, 3.12, or 3.13 (not 3.14 — MLX not yet compatible) |
| **Permissions** | Microphone + Accessibility |

---

## Installation

```bash
# 1. Clone
git clone https://github.com/samsam007b/square-dictate ~/Desktop/Square-Dictate
cd ~/Desktop/Square-Dictate

# 2. Create virtual environment
python3.13 -m venv .venv

# 3. Install dependencies
.venv/bin/pip install -r requirements.txt
```

> First launch will download the Whisper model (~1.5 GB for the default `whisper-large-v3-turbo`). This happens once.

---

## Usage

```bash
chmod +x run.sh
./run.sh
```

The app appears as an icon in your menubar. Click it to open the dashboard.

| Action | Shortcut |
|---|---|
| Start / stop recording | Hold Right Option (⌥) |
| Toggle mode (hands-free) | Double-tap Right Option |
| Secondary language | Hold Left Option |

---

## Permissions

On first launch, macOS will ask for two permissions:

1. **Microphone** — to record your voice
2. **Accessibility** — to paste transcribed text at your cursor (simulates Cmd+V)

If pasting doesn't work, go to **System Settings → Privacy & Security → Accessibility** and add Terminal (or the app) manually.

---

## Configuration

Settings are stored in `~/.config/sqwr-dictate/config.json` — never in the repo.

```json
{
  "hotkey_modifier": "ctrl",
  "hotkey_key": "space",
  "language": "fr",
  "secondary_language": "en",
  "model_repo": "mlx-community/whisper-large-v3-turbo",
  "sound_effects": true,
  "launch_at_login": false
}
```

### Available Whisper models

| Key | Model | RAM | Notes |
|---|---|---|---|
| `tiny` | whisper-tiny | ~80 MB | Fast, basic quality |
| `small` | whisper-small | ~500 MB | Good balance |
| `distil-large-v3` | distil-whisper-large-v3 | ~1 GB | Fast + high quality |
| `large-v3-turbo` | whisper-large-v3-turbo | ~1.5 GB | Best quality (default) |

---

## Build as a .app bundle

To install as a native macOS app (optional):

```bash
chmod +x build_app.sh
./build_app.sh
# → installs to /Applications/sqwr-dictate.app
```

> The build script preserves macOS TCC permissions across rebuilds — Accessibility and Microphone grants are not lost on update.

---

## Stack

| Library | Role |
|---|---|
| [mlx-whisper](https://github.com/ml-explore/mlx-examples) | Offline transcription on Apple Silicon GPU |
| [rumps](https://github.com/jaredks/rumps) | macOS menubar app framework |
| [sounddevice](https://python-sounddevice.readthedocs.io/) | Audio capture |
| [PyObjC](https://pyobjc.readthedocs.io/) | Global hotkeys + clipboard simulation |
| numpy | Energy-based VAD (silence trimming) |

---

## Project structure

```
square-dictate/
├── src/sqwr_dictate/
│   ├── app.py           # Main menubar app (rumps orchestrator)
│   ├── pipeline.py      # record → VAD → transcribe → paste
│   ├── hotkey.py        # Global NSEvent monitor (Right/Left Option)
│   ├── recorder.py      # AudioRecorder (sounddevice InputStream)
│   ├── vad.py           # Silence trimmer (energy-based numpy)
│   ├── transcriber.py   # mlx_whisper.transcribe()
│   ├── paster.py        # Clipboard save → set → CGEvent Cmd+V → restore
│   ├── overlay.py       # Floating status panel
│   ├── main_window.py   # Dashboard (History / Dictionary / Settings)
│   ├── history.py       # Persistent dictation history (JSON, 500 entries)
│   ├── dictionary.py    # Custom word replacements
│   ├── config.py        # Config management (~/.config/sqwr-dictate/)
│   └── permissions.py   # Accessibility + Microphone checks
├── icons/               # Menubar icons (idle, recording, transcribing, error)
├── requirements.txt
├── pyproject.toml
├── run.sh               # Launch from terminal
├── build_app.sh         # Build /Applications/sqwr-dictate.app
└── RECONSTRUCT.md       # Full technical blueprint (for AI-assisted rebuilds)
```

---

## RECONSTRUCT.md

The repo includes a [`RECONSTRUCT.md`](RECONSTRUCT.md) — a complete technical blueprint written for Claude Code. It documents every design decision, known pitfalls, and implementation pattern so the app can be rebuilt from scratch on any Apple Silicon Mac in a single session.

---

## License

MIT — free to use, modify, and distribute.

---

<div align="center">
<sub>Built with ♥ by <a href="https://sqwr.be">SQWR Studio</a></sub>
</div>
