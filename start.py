import argparse
from contextlib import closing
from hashlib import sha256
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import webbrowser


ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"
DEFAULT_PORT = 8115
APP_ID = "keukenhof-flowers"
PORT_FILE = ROOT / ".venv" / f"{APP_ID}.port"


def install_dependencies():
    requirements = ROOT / "requirements.txt"
    fingerprint = sha256(requirements.read_bytes()).hexdigest()
    marker = Path(sys.prefix) / f"{APP_ID}.requirements.sha256"
    if marker.is_file() and marker.read_text(encoding="ascii").strip() == fingerprint:
        return

    print("Installing Keukenhof Flowers dependencies...", flush=True)
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "-r", str(requirements)],
        check=True,
    )
    marker.write_text(fingerprint + "\n", encoding="ascii")


def read_running_port():
    try:
        return int(PORT_FILE.read_text(encoding="ascii"))
    except (OSError, ValueError):
        return 0


def is_running(port):
    if not 1 <= port <= 65535:
        return False
    try:
        with closing(HTTPConnection(HOST, port, timeout=0.5)) as connection:
            connection.request("GET", "/health")
            response = connection.getresponse()
            if response.status != 200:
                return False
            health = json.loads(response.read(4096))
            return isinstance(health, dict) and health.get("app") == APP_ID and health.get("status") == "ok"
    except (OSError, HTTPException, ValueError):
        return False


def find_running_port(preferred_port):
    return next((port for port in dict.fromkeys((preferred_port, read_running_port())) if is_running(port)), 0)


def open_when_ready(port, stopped):
    for _ in range(100):
        if is_running(port):
            webbrowser.open(f"http://{HOST}:{port}", new=2)
            return
        if stopped.wait(0.15):
            return


def show_running_site(port, no_browser):
    url = f"http://{HOST}:{port}"
    print(f"Keukenhof Flowers is already running at {url}", flush=True)
    if not no_browser:
        webbrowser.open(url, new=2)


def main():
    parser = argparse.ArgumentParser(description="Start Keukenhof Flowers locally")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--install-dependencies", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("--port must be between 0 and 65535")

    running_port = find_running_port(args.port)
    if running_port:
        show_running_site(running_port, args.no_browser)
        return 0

    if args.install_dependencies:
        if sys.prefix == sys.base_prefix:
            parser.error("Use start-keukenhof.cmd to install dependencies in the project virtual environment")
        install_dependencies()

    import uvicorn

    os.chdir(ROOT)
    with socket.socket() as listener:
        if os.name == "nt":
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            listener.bind((HOST, args.port))
        except OSError:
            running_port = find_running_port(args.port)
            if running_port:
                show_running_site(running_port, args.no_browser)
                return 0
            listener.bind((HOST, 0))

        port = listener.getsockname()[1]
        PORT_FILE.parent.mkdir(exist_ok=True)
        PORT_FILE.write_text(str(port), encoding="ascii")
        print(f"Keukenhof Flowers: http://{HOST}:{port}", flush=True)
        stopped = threading.Event()
        if not args.no_browser:
            threading.Thread(target=open_when_ready, args=(port, stopped), daemon=True).start()

        server = uvicorn.Server(uvicorn.Config("main:app", host=HOST, port=port))
        try:
            server.run(sockets=[listener])
        except KeyboardInterrupt:
            return 0
        finally:
            stopped.set()
        return 0 if server.started else 1


if __name__ == "__main__":
    raise SystemExit(main())
