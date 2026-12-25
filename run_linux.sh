#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
ulimit -c 0
export LD_LIBRARY_PATH="$PWD/.venv/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
if [ "$#" -eq 0 ]; then set -- -m desktop_app; fi
# Qt 6.9 requires newer Wayland symbols than Ubuntu 20.04 provides.
if [[ -d /mnt/wslg && -n ${DISPLAY:-} && -d .venv/lib/wslg ]]; then
    export LD_LIBRARY_PATH="$PWD/.venv/lib/wslg:$LD_LIBRARY_PATH"
    if [[ ${1:-} == -m && ${2:-} == desktop_app ]]; then
        export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-xcb}"
    fi
fi
exec .venv/bin/python -B "$@"
