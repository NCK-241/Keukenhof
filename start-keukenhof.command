#!/bin/bash

cd -- "$(dirname -- "$0")" || exit 1

if ! command -v python3 >/dev/null 2>&1 || ! python3 -c 'import sys; raise SystemExit(sys.version_info < (3, 10))'; then
    printf '%s\n' 'Keukenhof requires Python 3.10 or newer.' 'Download Python from https://www.python.org/downloads/macos/'
    exit 1
fi

if [ ! -x .venv/bin/python ]; then
    python3 -m venv .venv || exit 1
fi

exec .venv/bin/python start.py --install-dependencies
