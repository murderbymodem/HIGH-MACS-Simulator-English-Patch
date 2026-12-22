#!/bin/sh
# ./add_to_steam_linux.sh [options] [GAME_FOLDER]
exec python3 "$(dirname "$0")/add_to_steam.py" "$@"
