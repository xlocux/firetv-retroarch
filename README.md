# firetv-retroarch

Turn a Fire TV Stick into a retro console from your PC, over `adb`, and keep it in sync.

Drop your games in folders on the PC. `sync.py` copies them to the stick's SD card, builds RetroArch playlists with the right core per game, and fetches box art. `setup.py` does the one-time configuration of a new stick, so a second stick comes out identical.

> No ROMs, BIOS files or cheat files are included. Use dumps of games you own.

## Requirements

- Python 3.10+ and [`adb`](https://developer.android.com/tools/releases/platform-tools) in your `PATH`
- A Fire TV Stick with **ADB debugging** on (Settings → My Fire TV → Developer options)
- Extra storage, because the stick's own is tiny: a microSD in a USB card reader on a **Micro USB OTG cable with a power input** (the 2-in-1 type; the stick's port can't power the reader alone). The card must be **FAT32**, Fire OS refuses exFAT. A network share is an alternative I haven't tried.
- Tested on Fire TV Stick HD (AFTSS) and 4K (AFTMM), RetroArch 1.22.2

## Layout

Put games in these folders, next to the scripts:

| Folder | Core | Console |
|---|---|---|
| `MAME/` | MAME | Arcade |
| `NeoGeo/` | FinalBurn Neo | Neo Geo |
| `FCEUmm/` | FCEUmm | NES |
| `Snes9x/` | Snes9x | Super Nintendo |
| `mGBA/` | mGBA | Game Boy Advance |
| `ParaLLEl-N64/` | ParaLLEl N64 | Nintendo 64 |
| `PCSX-ReARMed/<game>/` | PCSX ReARMed | PlayStation (one folder per disc game) |
| `MegaDrive/` | Genesis Plus GX | Mega Drive |

Files dropped in the root are sorted into the right folder by extension. Playlists are named after the console (`Sony - PlayStation`, `Nintendo - Nintendo 64`, ...), so RetroArch shows the console icons.

## Use

```
python setup.py 192.168.1.50            # new stick: configure + install RetroArch if missing + sync
python setup.py 192.168.1.50 --format   # same, and FAT32-format an unreadable SD card (ERASES IT)
python sync.py 192.168.1.50             # everyday: copy new games, rebuild playlists, fetch thumbnails
python sync.py --dry-run                # show what would happen
python sync.py --delete                 # also remove from the stick what is no longer on the PC
```

`sync.py` only compares file sizes, closes RetroArch when something changed (so it reloads the playlists) and never touches the stick when the PC folder is empty.

## What setup.py configures

- RetroArch from the official build server, then its config: Dracula theme, bigger text, tidy menu, box art and snapshot previews
- Saves, states, screenshots and thumbnails on the SD card (the stick's own storage is tiny)
- **Xbox pad**: View button mapped, left stick works as a D-pad, Start + Select opens the menu, X/B swapped on arcade so jump sits on X
- **Fire TV remote fix**: RetroArch 1.22.2 turns the remote's centre button into Enter (66) but its bundled profile expects 23, so OK does nothing. `autoconfig/android/Amazon Fire TV Remote.cfg` fixes it. The other stock profiles are downloaded from [libretro](https://github.com/libretro/retroarch-joypad-autoconfig) the first time. Don't use *Update Controller Profiles* in RetroArch, it overwrites the fix.
- Per-game tuning: N64 renderer and resolution (per stick model), PS1 double resolution on the 4K stick, NES Arkanoid paddle off
- A **"! Core da installare"** menu entry reminding you of the cores below (the next `sync.py` removes it)

## Cores: one manual step

The stick keeps cores in RetroArch's private folder, which `adb` can't write to. Install them once on the TV: **Online Updater → Core Downloader**: MAME, FinalBurn Neo, FCEUmm, Snes9x, mGBA, ParaLLEl N64, PCSX ReARMed, Genesis Plus GX.

## Arcade notes

- MAME wants short set names: `bublbobl.zip`, not `Bubble Bobble.zip`. Add a readable title to `LABELS` in `sync.py`.
- Neo Geo needs a complete `neogeo.zip` BIOS in `NeoGeo/`. Some sets also need other BIOS files (e.g. `skns.zip`) in the same folder as the game; list them in `BIOS` so they don't show up as games.
- A game can need a different core than its folder: see `GAME_CORES`. FinalBurn Neo is faster than MAME on a Stick HD and runs sets MAME rejects when only PROM/PAL files are missing.
- PlayStation BIOS goes in `system/` (e.g. `scph1001.bin`); everything under `system/` is copied to RetroArch's system folder.

## Let Claude do it

If you use [Claude Code](https://docs.claude.com/en/docs/claude-code/overview), you can hand the whole job to it. This folder has a `CLAUDE.md` with the rules it needs (screenshot the TV before diagnosing, kill RetroArch before editing its config, never format without asking).

1. Install Claude Code and open a terminal in this folder: `claude`.
2. Make sure `adb` works from that terminal and the stick has ADB debugging on.
3. Ask in plain words: *"sync the new games to 192.168.1.50"*, *"Blood Bros doesn't start, check the screen"*, *"set up my second stick"*.

It runs the scripts, reads screenshots of the TV, fixes sets, and tunes games. It will ask before anything destructive. You still bring the ROMs, the BIOS files and a hand on the remote for the cores.

## BIOS files

They are copyrighted, so they are not in this repo (the `.gitignore` is a whitelist to keep it that way). What you need, and how to recognise the right file:

| File | Goes in | Needed for | How to check it |
|---|---|---|---|
| `neogeo.zip` | `NeoGeo/` | Neo Geo | the complete set from the MAME ROM set (38 files). It must contain `sp-s3.sp1` (CRC32 `91b64be3`), `sm1.sm1` (`94416d67`) and `sfix.sfix` (`c2ea0cfd`). An older or trimmed one fails silently |
| `skns.zip` | `MAME/` | Gals Panic S and other Super Kaneko Nova games | contains `sknse2.u10` (CRC32 `e2b9d7d1`) |
| `scph1001.bin` | `system/` | PlayStation | 512 KB, MD5 `924e392ed05558ffdb115408c263dccf` |

For arcade sets, FinalBurn Neo errors only show on the TV screen, not in the log: look at the picture first.

## License

MIT, see `LICENSE`. The controller profiles in `autoconfig/` come from [libretro/retroarch-joypad-autoconfig](https://github.com/libretro/retroarch-joypad-autoconfig).

## Cheats

FinalBurn Neo reads `.ini` cheat files from `system/fbneo/cheats/`. Get them from [finalburnneo/FBNeo-cheats](https://github.com/finalburnneo/FBNeo-cheats), drop the ones you want there, run `sync.py`. In game: Start + Select → Core Options → cheats. Games must run on FinalBurn Neo (`GAME_CORES`). For console games use RetroArch's Online Updater → Update Cheats.
