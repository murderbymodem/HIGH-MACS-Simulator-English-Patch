#!/bin/sh
# ./patch_linux.sh [--restore] [GAME_FOLDER]
exec python3 "$(dirname "$0")/patch_english.py" "$@"
