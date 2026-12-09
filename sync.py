"""Sync this folder to the Fire Stick SD card and rebuild the RetroArch playlists.

python sync.py            copy new/changed files
python sync.py --dry-run  only show what would happen
python sync.py --delete   also remove from the stick what is no longer on the PC
python sync.py 192.168.1.50 work on another stick (default 192.168.1.9, edit IP below)
"""
import http.client, json, re, shlex, shutil, subprocess, sys, tempfile, zipfile
from urllib.parse import quote
from urllib.request import urlopen
from pathlib import Path

IP = next((a for a in sys.argv[1:] if a[0].isdigit()), "192.168.1.9")
DEVICE = IP if ":" in IP else f"{IP}:5555"
ROOT = Path(__file__).parent
PLAYLISTS = "/sdcard/RetroArch/playlists"


def card_data(card):
    """The only folder on the SD card where RetroArch can write."""
    return f"/storage/{card}/Android/data/com.retroarch/files"
CORES = {  # folder: (core file, core name, rom extensions)
    "MAME": ("mamearcade", "Arcade (MAME)", ()),
    "mGBA": ("mgba", "Nintendo - Game Boy Advance (mGBA)", (".gba", ".gb", ".gbc")),
    "ParaLLEl-N64": ("parallel_n64", "Nintendo - Nintendo 64 (ParaLLEl N64)", (".z64", ".n64", ".v64")),
    "Snes9x": ("snes9x", "Nintendo - SNES / SFC (Snes9x)", (".smc", ".sfc")),
    "PCSX-ReARMed": ("pcsx_rearmed", "Sony - PlayStation (PCSX ReARMed)", ()),
    "FCEUmm": ("fceumm", "Nintendo - NES / Famicom (FCEUmm)", (".nes",)),
    "MegaDrive": ("genesis_plus_gx", "Sega - MS/GG/MD/CD (Genesis Plus GX)", (".md", ".gen", ".smd")),
    "NeoGeo": ("fbneo", "Arcade (FinalBurn Neo)", ()),
}
LABELS = {  # MAME needs short set names, so give them readable titles
    "bublbobl": "Bubble Bobble",
    "pbobbl2n": "Puzzle Bobble 2",
    "strhoop": "Street Hoop",
    "neobombe": "Neo Bomberman",
    "turfmast": "Neo Turf Masters",
    "rastan": "Rastan",
    "circusc": "Circus Charlie",
    "mslug2": "Metal Slug 2 - Super Vehicle-001/II",
    "toki": "Toki",
    "vendetta2pun": "Vendetta",
    "wboy": "Wonder Boy",
    "pkunwar": "Penguin-Kun Wars",
    "Street Fighter Collection [Disc2of2] (Street Fighter Alpha 2 Gold) [SLUS-00584]": "Street Fighter Alpha 2 Gold",
    "splatter": "Splatter House",
    "Castlevania": "Castlevania - Symphony of the Night",
    "Snow Bros": "Snow Brothers",
    "tumbleb": "Tumble Pop",
    "blktiger": "Black Tiger",
    "bloodbroja": 'Blood Bros.',
    "forgottna": 'Forgotten Worlds',
    "rastana": 'Rastan',
    "shadfrceu": 'Shadow Force',
    "xmenu": 'X-Men',
    "galpanica": "Gals Panic",
    "Columns (JU) (REV 00)": "Columns", "Combat Cars (JUE) [!]": "Combat Cars",
    "Shinobi III - Return of the Ninja Master (USA)": "Shinobi III - Return of the Ninja Master",
    "Mario Golf - Advance Tour (Italy)": "Mario Golf - Advance Tour",
    'ddsom': 'Dungeons & Dragons - Shadow over Mystara',
    'jojobane': "JoJo's Bizarre Adventure",
    'mcatadv': 'Magical Cat Adventure',
    'mkla1': 'Mortal Kombat',
    'samuraia': 'Samurai Aces',
    'shadfrce': 'Shadow Force',
    'snowbro3': 'Snow Brothers 3',
    'umk3': 'Ultimate Mortal Kombat 3',
    'xmen': 'X-Men',
    'ncommand': 'Ninja Commando',
    "fatfursp": "Fatal Fury Special",
    "Fatal Fury Special (E)(62580)": "Fatal Fury Special",
    "twinspri": "Twinkle Star Sprites",
    "tnzs": "The NewZealand Story",
    "atetris": "Tetris (Atari)",
    "chiller": "Chiller",
    "galpanic": "Gals Panic",
    "ganryu": "Ganryu",
    "kod": "The King of Dragons",
    "puzzledp": "Puzzle De Pon!",
    "tengai": "Tengai",
    "wjammers": "Windjammers",
    "wb3": "Wonder Boy III - Monster Lair",
    "lbowling": "League Bowling",
    "mysticri": "Mystic Riders",
    '19xx': '19XX - The War Against Destiny',
    '3wonders': 'Three Wonders',
    'altbeast': 'Altered Beast',
    'bjourney': "Blue's Journey",
    'bloodbro': 'Blood Bros.',
    'cabal': 'Cabal',
    'cadash': 'Cadash',
    'cninja': 'Caveman Ninja',
    'cotton2': 'Cotton 2',
    'dmnfrnt': 'Demon Front',
    'elvactr': 'Elevator Action Returns',
    'forgottn': 'Forgotten Worlds',
    'galpanis': 'Gals Panic S - Extra Edition',
    'ghouls': "Ghouls'n Ghosts",
    'hharry': "Hammerin' Harry",
    'maglord': 'Magician Lord',
    'mp_sonic': 'Sonic The Hedgehog (Mega-Play)',
    'nss_con3': 'Contra III (Nintendo Super System)',
    'outrun': 'Out Run',
    'pang3': 'Pang! 3',
    'pbobblen': 'Puzzle Bobble',
    'rtypeleo': 'R-Type Leo',
    'sengoku': 'Sengoku',
    'shinobi': 'Shinobi',
    'socbrawl': 'Soccer Brawl',
    'tmnt': 'Teenage Mutant Ninja Turtles',
    'wof': 'Warriors of Fate',
    "NEWZEALA_05196_02": "The New Zealand Story",
}
BIOS = {"neogeo.zip", "skns.zip"}
# games that need a different core than their folder's: rom name -> (core file, core name)
FBNEO = ("fbneo", "Arcade (FinalBurn Neo)")
GAME_CORES = {"blktiger": FBNEO,  # FBNeo has its cheats (system/fbneo/cheats)
              "cabal": FBNEO,   # MAME misses two PROMs in this set
              "cadash": FBNEO,  # too slow on MAME
              "tnzs": FBNEO,    # too slow on MAME
              "galpanis": FBNEO,  # too slow on MAME
              "hharry": FBNEO,    # MAME misses six PROM/PAL files in this set
              # sets MAME rejects, FBNeo runs
              "cninja": FBNEO,
              "kod": FBNEO,
              "mysticri": FBNEO,
              "rtypeleo": FBNEO,
              "vendetta2pun": FBNEO,
              "wb3": FBNEO,
              "wof": FBNEO,
              "bloodbroja": FBNEO,
              "forgottna": FBNEO,
              "rastana": FBNEO,
              "shadfrceu": FBNEO,
              "xmenu": FBNEO}
# on FBNeo so that their cheats work; drop a name to send it back to MAME
GAME_CORES |= dict.fromkeys("3wonders atetris bublbobl galpanica ghouls mcatadv outrun pang3 "
                            "pkunwar samuraia shinobi snowbro3 tmnt toki tumbleb wboy".split(), FBNEO)
DISC_LAUNCHERS = (".cue", ".chd", ".pbp", ".m3u")  # a disc game is several files, list only these
THUMB_SYSTEMS = {
    "MAME": "MAME",
    "mGBA": "Nintendo - Game Boy Advance",
    "ParaLLEl-N64": "Nintendo - Nintendo 64",
    "Snes9x": "Nintendo - Super Nintendo Entertainment System",
    "PCSX-ReARMed": "Sony - PlayStation",
    "FCEUmm": "Nintendo - Nintendo Entertainment System",
    "MegaDrive": "Sega - Mega Drive - Genesis",
    "NeoGeo": "MAME",  # same set names and titles
}
# menu names on the stick: libretro's official ones, so Ozone shows the console icons
PLAYLIST_NAMES = {
    "FCEUmm": "Nintendo - Nintendo Entertainment System",
    "Snes9x": "Nintendo - Super Nintendo Entertainment System",
    "mGBA": "Nintendo - Game Boy Advance",
    "ParaLLEl-N64": "Nintendo - Nintendo 64",
    "PCSX-ReARMed": "Sony - PlayStation",
    "MegaDrive": "Sega - Mega Drive - Genesis",
    "NeoGeo": "SNK - Neo Geo",
    "MAME": "Arcade",
}
DRY = "--dry-run" in sys.argv
CORES_NOTE = "! Core da installare"  # menu entry setup.py leaves on the TV, removed by the next sync


def adb(*args, check=True):
    r = subprocess.run(["adb", "-s", DEVICE, *args], capture_output=True, text=True, encoding="utf-8")
    if check and r.returncode:
        sys.exit(f"adb {args[0]} failed: {r.stderr.strip() or r.stdout.strip()}")
    return r.stdout


def extract_discs():
    """Unpack archives holding a disc image (.cue) into PCSX-ReARMed/<name>/, keep them in _archivi."""
    sevenzip = shutil.which("7z") or "C:/Program Files/7-Zip/7z.exe"
    disc_dir = ROOT / "PCSX-ReARMed"
    for f in [p for d in (ROOT, disc_dir) for p in d.glob("*") if p.suffix.lower() in (".zip", ".rar", ".7z")]:
        listing = subprocess.run([sevenzip, "l", "-slt", "-spd", "--", str(f)],
                                 capture_output=True, text=True, errors="replace").stdout
        if not re.search(r"^Path = .*\.cue$", listing, re.M | re.I):
            continue
        name = re.sub(r"\[.*?\]", "", f.stem).replace("_", "").strip(" .")
        target = disc_dir / name
        if target.exists():
            print(f"SKIPPED (already extracted? {target.name}): {f.name}")
            continue
        print(f"extract: {f.name} -> PCSX-ReARMed/{name}")
        if DRY:
            continue
        # 'e' drops the folders inside the archive, so nothing can be written outside target
        if subprocess.run([sevenzip, "e", "-spd", "-bso0", "-bsp0", f"-o{target}", "--", str(f)]).returncode > 1:  # 1 is only a warning (7z file named .zip)
            shutil.rmtree(target, ignore_errors=True)
            print(f"SKIPPED (broken archive): {f.name}")
            continue
        for d in [p for p in target.iterdir() if p.is_dir() and not any(p.iterdir())]:
            d.rmdir()
        (ROOT / "_archivi").mkdir(exist_ok=True)
        shutil.move(f, ROOT / "_archivi" / f.name)


def sort_loose_files():
    """Move files dropped in the root into their core folder, judging by extension."""
    for f in [p for p in ROOT.iterdir() if p.is_file() and p.suffix.lower() not in (".py", ".txt", ".crdownload", ".part")]:
        names = zipfile.ZipFile(f).namelist() if zipfile.is_zipfile(f) else [f.name]
        exts = {Path(n).suffix.lower() for n in names}
        folder = next((k for k, v in CORES.items() if exts & set(v[2])), None)
        if not folder or (ROOT / folder / f.name).exists():
            print(f"SKIPPED (move it into a core folder yourself): {f.name}")
        else:
            print(f"sort: {f.name} -> {folder}")
            if not DRY:
                (ROOT / folder).mkdir(exist_ok=True)
                shutil.move(f, ROOT / folder / f.name)


def title_key(name):
    """'Street Hoop _ Street Slam (DEM-004).png' and 'Street Hoop' give the same key."""
    name = re.split(r" _ | \(|\[", re.sub(r"\.png$", "", name))[0]
    return re.sub(r"[^a-z0-9]", "", name.lower())


def best_match(label, names):
    found = [n for n in names if title_key(n) == title_key(label)]
    prefer = ("(Neo-Geo", "(USA", "(World", "(Europe")
    return min(found, key=lambda n: (next((i for i, p in enumerate(prefer) if p in n), 9), len(n)), default=None)


def sync_thumbnails(folder, labels, card):
    """Box art and in-game snapshot per game, cached in ROOT/thumbnails. Returns True if the stick changed."""
    changed = False
    for kind in ("Named_Boxarts", "Named_Snaps"):
        rdir = f"{card_data(card)}/thumbnails/{PLAYLIST_NAMES.get(folder, folder)}/{kind}"
        have = set(adb("shell", f"ls {shlex.quote(rdir)}", check=False).splitlines())
        index = None
        for label in labels:
            png = re.sub(r'[&*/:`<>?\\|"]', "_", label) + ".png"  # RetroArch's own file naming
            if png in have:
                continue
            cached = ROOT / "thumbnails" / folder / kind / png
            if not cached.exists():
                repo = THUMB_SYSTEMS[folder].replace(" ", "_")
                base = f"https://raw.githubusercontent.com/libretro-thumbnails/{repo}/master/{kind}/"
                try:
                    if index is None:
                        # one folder at a time: the whole MAME tree is too big for the API
                        tree = f"https://api.github.com/repos/libretro-thumbnails/{repo}/git/trees/master:{kind}"
                        index = [e["path"] for e in json.load(urlopen(tree, timeout=60))["tree"]]
                    match = best_match(label, index)
                    if not match:
                        print(f"no {kind} found for: {label}")
                        continue
                    data = urlopen(base + quote(match), timeout=30).read()
                    if not data.startswith(b"\x89PNG"):  # the server stores aliases as text files
                        data = urlopen(base + quote(data.decode().strip()), timeout=30).read()
                except (OSError, ValueError, http.client.HTTPException) as e:  # previews are optional, never stop the ROM sync
                    print(f"thumbnail download failed for {label}: {e}")
                    continue
                if not DRY:
                    cached.parent.mkdir(parents=True, exist_ok=True)
                    cached.write_bytes(data)
            print(f"preview: {folder}/{kind}/{png}")
            changed = True
            if not DRY:
                adb("shell", f"mkdir -p {shlex.quote(rdir)}")
                adb("push", str(cached), f"{rdir}/{png}")
    return changed


def drop_old_name(folder, card):
    """A playlist still named after its folder: delete it and keep its previews under the new name."""
    new = PLAYLIST_NAMES.get(folder, folder)
    old_lpl = f"{PLAYLISTS}/{folder}.lpl"
    if new == folder or not adb("shell", f"ls {old_lpl}", check=False).strip().endswith(".lpl"):
        return False
    print(f"rename: {folder} -> {new}")
    if not DRY:
        old, dest = (shlex.quote(f"{card_data(card)}/thumbnails/{n}") for n in (folder, new))
        adb("shell", f"if [ -d {old} ] && [ ! -e {dest} ]; then mv {old} {dest}; fi; rm {old_lpl}")
    return True


def push_playlist(name, playlist):
    """Write the playlist if its games, titles or cores differ from the one on the stick."""
    old = adb("shell", f"cat {shlex.quote(f'{PLAYLISTS}/{name}.lpl')}", check=False)
    try:
        old_items = sorted((i["path"], i["label"], i["core_path"]) for i in json.loads(old)["items"])
    except (ValueError, KeyError):
        old_items = None
    if old_items == sorted((i["path"], i["label"], i["core_path"]) for i in playlist["items"]):
        return False
    print(f"playlist: {name} ({len(playlist['items'])} games)")
    if not DRY:
        with tempfile.TemporaryDirectory() as tmp:
            lpl = Path(tmp, f"{name}.lpl")
            lpl.write_text(json.dumps(playlist, indent=2), encoding="utf-8")
            adb("push", str(lpl), f"{PLAYLISTS}/{name}.lpl")
    return True


def main():
    subprocess.run(["adb", "connect", DEVICE], capture_output=True)
    volumes = [l.split() for l in adb("shell", "sm list-volumes public").splitlines()]
    card = next((v[2] for v in volumes if len(v) == 3 and v[1] == "mounted"), None)
    if not card:
        sys.exit("SD card not mounted on the stick")
    remote_root = f"/storage/{card}/roms"

    extract_discs()
    sort_loose_files()
    changed = False
    for f in (p for p in (ROOT / "system").rglob("*") if p.is_file()):  # BIOS files and FBNeo cheats
        rel = f.relative_to(ROOT / "system").as_posix()
        target = f"/sdcard/RetroArch/system/{rel}"
        size = adb("shell", f"stat -c %s {shlex.quote(target)}", check=False).strip()
        if size != str(f.stat().st_size):
            print(f"copy: system/{rel}")
            changed = True
            if not DRY:
                adb("push", str(f), target)
    if not DRY:
        adb("shell", f"rm -f {shlex.quote(f'{PLAYLISTS}/{CORES_NOTE}.lpl')}")
    for folder, (core, core_name, _) in CORES.items():
        local = {f.relative_to(ROOT / folder).as_posix(): f for f in (ROOT / folder).rglob("*")
                 if f.is_file() and f.suffix.lower() not in (".crdownload", ".part")}  # still downloading
        rdir = f"{remote_root}/{folder}"
        listing = adb("shell", f"mkdir -p {shlex.quote(rdir)}; cd {shlex.quote(rdir)} && "
                               "find . -type f -exec stat -c '%s|%n' {} +")
        remote = {n[2:]: int(s) for s, n in (l.split("|", 1) for l in listing.splitlines())}

        for name, f in local.items():
            if folder == "MAME" and (" " in name or name != name.lower()):
                print(f"WARNING: MAME will not start '{name}', rename it to its set name")
            # shortcut: compares size only, hash the files if a same-size ROM ever gets replaced
            if remote.get(name) != f.stat().st_size:
                print(f"copy: {folder}/{name}")
                changed = True
                if not DRY:
                    adb("push", str(f), f"{rdir}/{name}")
        for name in remote.keys() - local.keys():
            if "--delete" in sys.argv and local:  # an empty local folder never wipes the stick
                print(f"delete: {folder}/{name}")
                changed = True
                if not DRY:
                    adb("shell", f"rm {shlex.quote(f'{rdir}/{name}')}")
            else:
                print(f"only on the stick: {folder}/{name}")

        games = set(local) | (set(remote) if "--delete" not in sys.argv or not local else set())
        path = f"/data/data/com.retroarch/cores/{core}_libretro_android.so"
        playlist = {"version": "1.5", "default_core_path": path, "default_core_name": core_name, "items": [
            {"path": f"{rdir}/{n}", "label": LABELS.get(Path(n).stem, Path(n).stem), "core_path": path,
             "core_name": core_name, "crc32": "DETECT", "db_name": f"{PLAYLIST_NAMES.get(folder, folder)}.lpl"}
            for n in sorted(games - BIOS)
            if folder != "PCSX-ReARMed" or n.lower().endswith(DISC_LAUNCHERS)]}
        for item in playlist["items"]:
            if override := GAME_CORES.get(Path(item["path"]).stem):
                item["core_path"] = f"/data/data/com.retroarch/cores/{override[0]}_libretro_android.so"
                item["core_name"] = override[1]
        changed |= drop_old_name(folder, card)
        changed |= sync_thumbnails(folder, [i["label"] for i in playlist["items"]], card)
        changed |= push_playlist(PLAYLIST_NAMES.get(folder, folder), playlist)

    if changed and not DRY:
        adb("shell", "am force-stop com.retroarch")  # so RetroArch reloads the playlists
        print("done, RetroArch closed: reopen it on the TV")
    else:
        print("dry run, nothing changed" if DRY else "already in sync")


if __name__ == "__main__":
    main()
