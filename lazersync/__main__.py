"""Starts the engine and the web page."""

import argparse
import logging
import sys
import webbrowser

from lazersync import __version__
from lazersync.audio import AudioInput, FakeAudioInput
from lazersync.engine import Engine
from lazersync.settings import Settings
from lazersync.web import HOST, WebServer

DEFAULT_PORT = 8765


def main() -> int:
    parser = argparse.ArgumentParser(prog="lazersync", description="Makes your keyboard react to music.")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="port of the web page")
    parser.add_argument("--no-browser", action="store_true", help="do not open the web page")
    parser.add_argument("--test", action="store_true", help="use a made-up beat instead of real sound")
    parser.add_argument("--version", action="version", version=f"Lazersync {__version__}")
    options = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    settings = Settings()
    engine = Engine(settings, FakeAudioInput if options.test else AudioInput)
    try:
        server = WebServer(options.port, settings, engine)
    except OSError as error:
        print(f"Could not use port {options.port}. Is Lazersync already running? ({error})", file=sys.stderr)
        if not options.no_browser:
            webbrowser.open(f"http://{HOST}:{options.port}")  # Most likely the copy that is already running
        return 1

    engine.start()
    print(f"Lazersync {__version__} is running at {server.url}  (Ctrl+C to stop)")
    if not options.no_browser:
        webbrowser.open(server.url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        engine.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
