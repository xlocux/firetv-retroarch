# Fire TV Stick + RetroArch

This folder drives one or more Fire TV Sticks over `adb`. `sync.py` copies games and rebuilds the RetroArch playlists, `setup.py` configures a new stick. Read `README.md` first.

## Rules (learned the hard way)

- **Look at the screen before you act or diagnose**: `adb -s <ip>:5555 exec-out screencap -p > shot.png`, then read the image. FinalBurn Neo errors only appear on the TV, never in the log.
- **Force-stop RetroArch before editing its config** (`am force-stop com.retroarch`): it rewrites `retroarch.cfg` on exit and undoes your edit.
- Test input inside a **started game**: attract-mode demos move by themselves and fool you.
- Don't launch every game in a row to "check them all". Launch the one you are working on.
- Keep the FPS counter off.
- Formatting the SD card (`setup.py --format`) **erases it**: ask first, every time.
- Cores can't be installed over `adb` (RetroArch's private folder). The user installs them from Online Updater → Core Downloader.
- Never use RetroArch's "Update Controller Profiles": it overwrites the fixed Fire TV Remote profile in `autoconfig/`.
- Never commit ROMs, BIOS files or cheat files (`.gitignore` is a whitelist), and never download them: the user supplies their own.

## How to work

- New games: put them in the folder of their core (see the table in the README), then `python sync.py <ip>`. Use `--dry-run` to preview.
- A game that doesn't start: screenshot first. For arcade zips, compare CRCs with MAME's `-listxml` and the FinalBurn Neo dat. The zip may be a differently named set (rename it), or MAME may miss only PROM/PAL files that FinalBurn Neo ignores: move that game to FinalBurn Neo in `GAME_CORES` in `sync.py`.
- Pressing keys on the stick: `sendevent` on the remote's input device (find it with `getevent -lp`).
- Per-game core options and remaps live under `/sdcard/RetroArch/config/`; put new ones in `setup.py` so a second stick gets them too.
