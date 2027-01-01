# Lazersync

Makes a keyboard running [Lazercore](https://github.com/pk-vishnu/lazercore) react to whatever your PC is playing. You control it from a small web page on your own PC.

![Recording 2025-01-16 224056](https://github.com/user-attachments/assets/ca12cc01-f1ae-485b-a1c1-86045b8bfca5)

## Install

On Windows you can download `lazersync.exe` from the releases page and run it. Closing its window stops it.

To run it from source instead, you need Python 3.10 or newer, and Lazercore firmware with the audio visualizer.

On Windows:

```
py -m venv .venv
.venv\Scripts\pip install -e .
```

On Linux and macOS, install PortAudio first, then:

```
python3 -m venv .venv
.venv/bin/pip install -e .
```

## Use

1. Run `.venv\Scripts\lazersync` (`.venv/bin/lazersync` on Linux and macOS). The page opens at http://127.0.0.1:8765.
2. Press `Fn + Right Shift + the volume knob` to turn on the visualizer. Press the knob again to turn it off.
3. Pick what to listen to, a pattern, and how it looks. Changes apply straight away.

You can close the page, and the lights keep going. Press Ctrl+C in the terminal to stop.

- `--test` uses a made-up beat instead of real sound.
- `--no-browser` starts without opening the page.
- `--port` changes the port of the page.

Windows can listen to what the PC is playing. Linux and macOS only see inputs, so there you need a monitor or loopback input. If you plug in a device or change the default output while it is running, press **Refresh devices**.

Settings are saved in `.lazersync.json` in your home folder.

## How it works

```
audio.py  ->  analysis.py  ->  engine.py  ->  keyboard.py  ->  keyboard draws the pattern
(sound)       (6 bands, beats)     ^          (raw HID)
                                   |
                     web.py  ->  settings.py
```

`protocol.py` describes the messages. The firmware's side is in `audio/audio_protocol.h` in Lazercore.

## Add a pattern

1. In Lazercore, add the pattern as described in `audio/patterns/patterns.h`, and flash the keyboard.
2. In `lazersync/settings.py`, add its name and sliders to `PATTERNS`, in the same position. The page picks it up by itself.
3. Optionally, repeat its maths in `lazersync/preview.js` so the page can preview it.

## Develop

```
.venv\Scripts\pip install -e .[dev]
.venv\Scripts\python -m unittest
.venv\Scripts\ruff check .
```

To build `dist\lazersync.exe`:

```
.venv\Scripts\pyinstaller --onefile --name lazersync --collect-data lazersync lazersync/__main__.py
```
