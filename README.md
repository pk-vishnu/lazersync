# Lazersync

Makes a keyboard running [Lazercore](https://github.com/pk-vishnu/lazercore) react to whatever your PC is playing. You control it from a small web page on your own PC.

![Recording 2025-01-16 224056](https://github.com/user-attachments/assets/ca12cc01-f1ae-485b-a1c1-86045b8bfca5)

## Install on Windows

1. Flash your keyboard with the newest firmware from the [Lazercore releases](https://github.com/pk-vishnu/lazercore/releases). It must include the audio visualizer. The Lazercore readme explains how to flash.
2. Download `lazersync.exe` from the [Lazersync releases](https://github.com/pk-vishnu/lazersync/releases). You don't need to install it, or Python.
3. Run it. It isn't signed, so Windows may warn you the first time. Choose **More info**, then **Run anyway**.

A small window opens, and then the control page in your browser. Closing the small window stops Lazersync. To update, replace the file with a newer one. Your settings are kept.

## Install on Linux, macOS, or from source

You need Python 3.10 or newer, and the same firmware as above.

Windows:

```
py -m venv .venv
.venv\Scripts\pip install -e .
```

Linux and macOS:

```
python3 -m venv .venv
.venv/bin/pip install -e .
```

Install PortAudio before that: `sudo apt install gcc python3-dev portaudio19-dev` on Debian and Ubuntu, or `brew install portaudio` on macOS.

These systems don't let Lazersync listen to what the PC is playing directly:

- **Linux:** while Lazersync runs, open `pavucontrol`, and on the Recording tab set it to the "Monitor of" your output.
- **macOS:** install a loopback device such as [BlackHole](https://github.com/ExistentialAudio/BlackHole), and pick it under **Listen to**.

Linux also needs permission to talk to the keyboard. Run this once, then plug the keyboard in again:

```
echo 'KERNEL=="hidraw*", ATTRS{idVendor}=="342d", ATTRS{idProduct}=="e484", TAG+="uaccess"' | sudo tee /etc/udev/rules.d/70-lazercore.rules
sudo udevadm control --reload-rules
```

Lazersync is used and tested on Windows. Linux and macOS have not been tried with a real keyboard yet.

## Use

1. Run `lazersync.exe`, or from source `.venv\Scripts\lazersync` (`.venv/bin/lazersync` on Linux and macOS). The page opens at http://127.0.0.1:8765.
2. Press `Fn + Right Shift + the volume knob` to turn on the visualizer. Press the knob again to turn it off.
3. Pick what to listen to, a pattern, and how it looks. Changes apply straight away.

You can close the page, and the lights keep going. Press Ctrl+C in the terminal, or close it, to stop.

Options:

- `--test` uses a made-up beat instead of real sound.
- `--no-browser` starts without opening the page.
- `--port` changes the port of the page.

If you plug in a device or change the default output while it is running, press **Refresh devices**.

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

The version number is in `lazersync/__init__.py`.

```
.venv\Scripts\pip install -e .[dev]
.venv\Scripts\python -m unittest
.venv\Scripts\ruff check .
```

To build `dist\lazersync.exe`:

```
.venv\Scripts\pyinstaller --onefile --name lazersync --collect-data lazersync lazersync/__main__.py
```
