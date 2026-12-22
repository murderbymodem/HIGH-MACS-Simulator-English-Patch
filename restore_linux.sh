#!/bin/sh
# ./restore_linux.sh [GAME_FOLDER]
exec python3 "$(dirname "$0")/patch_english.py" --restore "$@"
