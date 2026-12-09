"""Set up RetroArch on a new Fire Stick, then run sync.py on it.

python setup.py 192.168.1.50           configure the stick and copy the games
python setup.py 192.168.1.50 --format  same, and format an unreadable SD card first (ERASES IT)

Before: enable ADB debugging on the stick. RetroArch is installed if missing.
"""
import io, subprocess, sys, time, zipfile
from pathlib import Path
from urllib.request import urlopen, urlretrieve
import sync

CFG = "/sdcard/Android/data/com.retroarch/files/retroarch.cfg"
VERSION = "1.22.2"
CONFIG = {
    # Xbox Series pad: Fire OS sends View as BUTTON_SELECT (109), the autoconfig expects 4
    "input_player1_select_btn": "109",
    "input_player1_analog_dpad_mode": "1",  # left stick works as D-pad in 2D games
    # own controller profiles (autoconfig/): RetroArch 1.22.2 turns the remote's centre key into Enter (66),
    # its bundled profile still expects 23
    "joypad_autoconfig_dir": "/storage/emulated/0/RetroArch/autoconfig",
    "input_menu_toggle_gamepad_combo": "4",  # Start + Select opens the menu
    # tidy menu, bigger text, box art + snapshot
    **{k: "false" for k in (
        "content_show_history content_show_images content_show_netplay content_show_explore "
        "menu_show_help menu_show_reboot menu_show_shutdown menu_show_restart_retroarch "
        "menu_show_configurations menu_show_sublabels playlist_show_sublabels playlist_show_entry_idx").split()},
    "content_show_add_entry": "0",
    "content_show_contentless_cores": "0",
    "ozone_menu_color_theme": "7",  # Dracula
    "menu_use_preferred_system_color_theme": "false",
    "ozone_font_scale": "1",
    "ozone_font_scale_factor_global": "1.200000",
    "menu_thumbnails": "3",
    "menu_left_thumbnails": "1",
}
CORE_OPTIONS = {  # (core, file name): Mario Kart 64 only runs with the light GL renderer on this GPU
    ("ParaLLEl N64", "ParaLLEl N64"): 'parallel-n64-gfxplugin = "rice"\nparallel-n64-screensize = "320x240"\n',
    # rice draws Yoshi's Story backgrounds wrong
    ("ParaLLEl N64", "Yoshi'\\''s Story"):  # the name goes inside single quotes in the shell script
        'parallel-n64-gfxplugin = "glide64"\nparallel-n64-screensize = "640x480"\n',
    # per game (file name = ROM name): sharper picture for Zelda
    ("ParaLLEl N64", "Legend of Zelda, The - Ocarina of Time (U) (V1.2) [!]"):
        'parallel-n64-gfxplugin = "glide64"\nparallel-n64-screensize = "640x480"\n',
}
# Fire TV Stick 4K (AFTMM) is faster: these replace/add to the values above. Measured at ~60 fps there.
GLIDE = 'parallel-n64-gfxplugin = "glide64"\nparallel-n64-screensize = "{}"\n'
MODEL_OPTIONS = {"AFTMM": {
    ("ParaLLEl N64", "Mario Kart 64"): GLIDE.format("640x480"),
    ("ParaLLEl N64", "Legend of Zelda, The - Ocarina of Time (U) (V1.2) [!]"): GLIDE.format("960x720"),
    ("PCSX-ReARMed", "PCSX-ReARMed"):  # double internal resolution
        'pcsx_rearmed_neon_enhancement_enable = "enabled"\npcsx_rearmed_neon_enhancement_no_main = "disabled"\n',
}}


def shell(script):
    r = subprocess.run(["adb", "-s", sync.DEVICE, "shell", "sh"], input=script.encode(), capture_output=True)
    if r.returncode:
        sys.exit(f"adb shell failed: {r.stderr.decode().strip()}")
    return r.stdout.decode()


def sd_card():
    volumes = [l.split() for l in shell("sm list-volumes public").splitlines()]
    return next((v[2] for v in volumes if len(v) == 3 and v[1] == "mounted"), None)


def install_retroarch():
    """Official APK from the libretro build server, cached in apk/. An installed copy is left alone."""
    if "package:com.retroarch" in shell("pm list packages com.retroarch").split():
        return
    name = "RetroArch.apk"  # the _ra32/_aarch64 builds use other package names, paths would not match
    apk = sync.ROOT / "apk" / f"{VERSION}-{name}"
    if not apk.exists():
        print(f"downloading {name} (about 200 MB)...")
        apk.parent.mkdir(exist_ok=True)
        part = apk.with_suffix(".part")
        urlretrieve(f"https://buildbot.libretro.com/stable/{VERSION}/android/{name}", part)
        part.rename(apk)  # only a complete download gets the final name
    print("installing RetroArch...")
    r = subprocess.run(["adb", "-s", sync.DEVICE, "install", str(apk)], capture_output=True, text=True)
    if r.returncode or "Success" not in r.stdout:
        sys.exit(f"install failed: {r.stdout}{r.stderr}")
    for perm in ("READ_EXTERNAL_STORAGE", "WRITE_EXTERNAL_STORAGE"):
        shell(f"pm grant com.retroarch android.permission.{perm}")
    print("first start of RetroArch (30 s)...")
    shell("monkey -p com.retroarch -c android.intent.category.LEANBACK_LAUNCHER 1 >/dev/null 2>&1")
    time.sleep(30)  # it unpacks its assets on the first run
    shell(f"am force-stop com.retroarch; mkdir -p {CFG.rsplit('/', 1)[0]}; touch {CFG}")


AUTOCONFIG = "https://github.com/libretro/retroarch-joypad-autoconfig/archive/refs/heads/master.zip"


def fetch_autoconfig():
    """autoconfig/android holds our fixed remote profile; add libretro's stock Android ones beside it."""
    dest = sync.ROOT / "autoconfig" / "android"
    if len(list(dest.glob("*.cfg"))) > 20:
        return
    print("downloading the stock controller profiles...")
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(urlopen(AUTOCONFIG).read())) as z:
        for n in z.namelist():
            name = Path(n).name
            if "/android/" in n and name.endswith(".cfg") and not (dest / name).exists():  # ours wins
                (dest / name).write_bytes(z.read(n))


def main():
    if not any(a[0].isdigit() for a in sys.argv[1:]):
        sys.exit(__doc__)
    subprocess.run(["adb", "connect", sync.DEVICE], capture_output=True)
    if "device" not in subprocess.run(["adb", "-s", sync.DEVICE, "get-state"], capture_output=True, text=True).stdout:
        sys.exit("Cannot talk to the stick: enable ADB debugging and accept the prompt on the TV")
    install_retroarch()
    if "yes" not in shell(f"[ -f {CFG} ] && echo yes || echo no"):
        sys.exit("Open RetroArch once on the TV, quit it, then run this again")

    card = sd_card()
    if not card and "--format" in sys.argv:
        disks = shell("sm list-disks").split()
        if len(disks) != 1:
            sys.exit(f"expected exactly one USB disk, found {len(disks)}")
        print("formatting the SD card as FAT32...")
        shell(f"sm partition {disks[0]} public; sleep 20")
        card = sd_card()
    if not card:
        sys.exit("No readable SD card. Plug it in; if it is exFAT, add --format (ERASES IT)")

    data = sync.card_data(card)  # saves live on the card so the stick never fills up
    config = CONFIG | {"rgui_browser_directory": f"/storage/{card}/roms",
                       "savefile_directory": f"{data}/saves", "savestate_directory": f"{data}/states",
                       "screenshot_directory": f"{data}/screenshots", "thumbnails_directory": f"{data}/thumbnails"}
    script = [
        "set -e",
        "am force-stop com.retroarch",  # RetroArch rewrites its config on exit
        f"[ -f {CFG}.before-setup ] || cp {CFG} {CFG}.before-setup",
    ]
    for key, value in config.items():
        script += [f"sed -i '/^{key} = /d' {CFG}", f"""echo '{key} = "{value}"' >> {CFG}"""]
    # NES Arkanoid: unplug the emulated paddle (port 2 = plain pad), so D-pad and stick work
    remap = "/sdcard/RetroArch/config/remaps/FCEUmm"
    script += [f"mkdir -p '{remap}'", f"echo 'input_libretro_device_p2 = \"513\"' > '{remap}/Arkanoid.rmp'"]
    # arcade: swap Xbox X and B (RetroPad Y=1, A=8), so jump sits on X
    swap = "".join(f'input_player{p}_btn_a = "1"\ninput_player{p}_btn_y = "8"\n' for p in (1, 2))
    script += ["mkdir -p /sdcard/RetroArch/config/remaps/MAME", f"printf '%s' '{swap}' > /sdcard/RetroArch/config/remaps/MAME/MAME.rmp"]
    script += ["mkdir -p '/sdcard/RetroArch/config/remaps/FinalBurn Neo'",
               f"printf '%s' '{swap}' > '/sdcard/RetroArch/config/remaps/FinalBurn Neo/FinalBurn Neo.rmp'"]
    fetch_autoconfig()
    shell("mkdir -p /sdcard/RetroArch/autoconfig")
    subprocess.run(["adb", "-s", sync.DEVICE, "push", str(sync.ROOT / "autoconfig" / "android"),
                    "/sdcard/RetroArch/autoconfig/"], check=True, capture_output=True)
    model = shell("getprop ro.product.model").strip()
    for (core, name), text in {**CORE_OPTIONS, **MODEL_OPTIONS.get(model, {})}.items():
        folder = f"/sdcard/RetroArch/config/{core}"
        script += [f"mkdir -p '{folder}'", f"printf '%s' '{text}' > '{folder}/{name}.opt'"]
    # the save folders must exist, or RetroArch silently falls back to internal storage
    script.append(f"mkdir -p /sdcard/RetroArch/playlists {data}/saves {data}/states {data}/screenshots {data}/thumbnails")
    shell("\n".join(script) + "\n")
    print(f"configured, SD card {card}")

    sync.main()
    print("\nStill to do on the TV: Online Updater > Core Downloader, install")
    for _, name, _ in sync.CORES.values():
        print(f"  - {name}")
    # same list on the TV; the stick does not let adb see which cores are already there
    sync.push_playlist(sync.CORES_NOTE, {"version": "1.5", "items": [
        {"path": f"/sdcard/{core}", "label": name, "core_path": "DETECT", "core_name": "DETECT",
         "crc32": "DETECT", "db_name": f"{sync.CORES_NOTE}.lpl"} for core, name, _ in sync.CORES.values()]})
    shell("am force-stop com.retroarch")


if __name__ == "__main__":
    main()
