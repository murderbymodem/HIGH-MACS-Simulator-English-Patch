# HIGH-MACS Simulator English Patch

An unofficial English translation patch for **HIGH-MACS Simulator v1.0.5**, a free Japanese 3D mech combat game for Windows.

![HIGH-MACS Simulator main menu](screenshots/main-menu.png)

It translates the menus, briefings, maps, mission dialogue, cockpit hints, radio messages, results, medals and endings. The voices stay in Japanese, as do the staff names in the end credits and the game's own `readme.txt`.

The patch works on Windows and Linux, and has been played on Linux through Proton.

![Mission 2 briefing in English, explaining that Russia has moved to re-annex Ukraine and that the APC is sending forces to Kharkov](screenshots/mission-02-briefing.png)

*The translated Mission 2 briefing.*

## Get the game

This repository does not contain the game. Download it from the official website:

- **Official website:** https://ggsim.grape-vine.jp/
- **Direct download (v1.0.5):** https://ggsim.grape-vine.jp/files/high_macs_sim_v105.zip

The patch only works with v1.0.5.

## Install the patch

You need Python 3.6 or newer. Most Linux systems already have it. On Windows, get it from [python.org](https://www.python.org/downloads/).

1. Download the game and unzip it.
2. Download `HIGH-MACS-English-Patch-v1.0.zip` from the [Releases page](https://github.com/murderbymodem/HIGH-MACS-Simulator-English-Patch/releases) and unzip it. If that file isn't listed there, use **Code → Download ZIP** on this page instead.
3. Put the unzipped patch folder inside the game folder, next to `high_macs_sim.exe`.
4. Run the patcher:
   - **Windows:** double-click `patch_windows.bat`.
   - **Linux:** open a terminal in the patch folder and run the command below. Run it directly, not through Proton or Wine.

     ```bash
     ./patch_linux.sh
     ```

5. Start `high_macs_sim.exe` as usual. On Linux, use Proton or Wine.

Patching takes about 15 seconds. You can also keep the patch somewhere else and give it the game folder:

```bash
./patch_linux.sh "/path/to/high_macs_sim_v105"
```

The patcher checks the game files first. If one it needs is not the original v1.0.5 version, it stops without changing anything. It does not touch saves or replays.

## Go back to Japanese

Run `restore_windows.bat` or `./restore_linux.sh`. The original files are kept in `japanese_backup` inside the game folder, so don't delete that folder if you may want them back.

## Default controls

These are the FPS-style defaults. You can change them under CONFIGURATIONS.

| Action | Input |
| --- | --- |
| Forward / back | W / S |
| Left / right | A / D |
| Jump | Shift |
| Look and turn | Mouse |
| Fire | Left mouse button |
| Select weapon | Middle mouse button |
| Turn upper body | Right mouse button + mouse |
| Zoom | Mouse wheel |
| Night vision | X |
| Switch waypoint | C |
| Flares | Q |

If the right stick's axes are swapped on an Xbox-type controller, use **ADJUST RIGHT ANALOG KEY (JOYPAD)** under CONFIGURATIONS.

## Credits

HIGH-MACS Simulator was made by **Grape** and the **#GG_sim project**, who hold the copyright to the game. All credit for the game goes to them.

- Official website: https://ggsim.grape-vine.jp/
- Grape on X: https://x.com/grape2004

This patch is a fan project. It is not made or endorsed by the game's authors, so please don't send them problems with the translation. Open an issue here instead.

The official site states that the game is the work of a private group and has no connection with Game Arts Co., Ltd.

## License

The [MIT License](LICENSE) covers the patcher and the translation only. It does not cover the game, its artwork or the screenshots. The game's authors do not allow it to be redistributed, so please link to the official website rather than sharing the game or a patched copy.
