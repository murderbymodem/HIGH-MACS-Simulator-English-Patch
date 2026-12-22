#!/usr/bin/env python3
"""Add HIGH-MACS Simulator to your Steam library, with artwork.

Usage:  python3 add_to_steam.py [options] [GAME_FOLDER]

  --proton NAME   Linux: Proton version to use (see --list-proton)
  --list-proton   Linux: show the Proton versions found
  --launch-options TEXT
                  set these launch options ("" for none). By default, on Linux,
                  the game is run full screen through Gamescope if you have it
  --replace-art   replace library artwork you have already set for the game
  --user ID       Steam account to use (a folder name in Steam's "userdata")
  --steam FOLDER  where Steam is installed, if it is not found by itself
  --remove        take the game out of the library again

Close Steam completely first. Needs Python 3.6 or newer and nothing else.
"""
import argparse, os, re, shutil, struct, subprocess, sys, time, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from patch_english import PatchError, find_game, read

NAME = "HIGH-MACS Simulator"
WINDOWS = os.name == "nt"
ART = {"p": "capsule.jpg", "": "header.jpg", "_hero": "hero.jpg", "_logo": "logo.png", "_icon": "icon.png"}
LOGO_POSITION = (b'{"nVersion":1,"logoPosition":{"pinnedPosition":"BottomLeft",'
                 b'"nWidthPct":34,"nHeightPct":40}}')


# ------------------------------------------------- shortcuts.vdf (binary)
# A map is a list of [type, key, value]; types: 0 map, 1 string, 2 32-bit number.
def bin_parse(d):
    def cstr(p):
        e = d.index(b"\0", p)
        return d[p:e], e + 1

    def table(p):
        out = []
        while d[p] != 8:
            t = d[p]
            key, p = cstr(p + 1)
            if t == 0:
                val, p = table(p)
            elif t == 1:
                val, p = cstr(p)
            elif t in (2, 3, 4, 6):
                val, p = d[p:p + 4], p + 4
            elif t in (7, 10):
                val, p = d[p:p + 8], p + 8
            else:
                raise ValueError
            out.append([t, key, val])
        return out, p + 1

    try:
        root, p = table(0)
        if p != len(d) or bin_build(root) != d:
            raise ValueError
    except (ValueError, IndexError):
        raise PatchError("Steam's shortcuts.vdf has an unexpected format. Nothing was changed.")
    return root


def bin_build(items):
    out = b""
    for t, key, val in items:
        out += bytes([t]) + key + b"\0" + (bin_build(val) if t == 0 else val + b"\0" if t == 1 else val)
    return out + b"\x08"


def get(items, key):
    for it in items:
        if it[1].lower() == key.lower():
            return it
    return None


def put(items, t, key, val):
    it = get(items, key)
    if it:
        it[0], it[2] = t, val
    else:
        items.append([t, key, val])


def same_file(a, b):
    norm = lambda p: os.path.normcase(os.path.realpath(p))
    return norm(a) == norm(b)


def find_entry(games, exe):
    for g in games:
        e = get(g[2], b"Exe") if g[0] == 0 else None
        if e and e[0] == 1:
            path = os.fsdecode(e[2]).strip().strip('"')
            if path and same_file(path, exe):
                return g
    return None


# ------------------------------------------------------ config.vdf (text)
TOKEN = re.compile(r'"((?:\\.|[^"\\])*)"|([{}])|//[^\n]*')


def text_parse(s):
    """Return a tree of [key, value or children, start, end]."""
    toks = [m for m in TOKEN.finditer(s) if m.group(1) is not None or m.group(2)]
    pos = 0

    def table(top):
        nonlocal pos
        out = []
        while pos < len(toks):
            k = toks[pos]
            if k.group(2) == "}" and not top:
                return out
            if k.group(2) or pos + 1 >= len(toks):
                raise ValueError
            v = toks[pos + 1]
            pos += 2
            if v.group(2) == "{":
                kids = table(False)
                if pos >= len(toks):
                    raise ValueError
                out.append([k.group(1), kids, k.start(), toks[pos].start()])
                pos += 1
            elif v.group(2):
                raise ValueError
            else:
                out.append([k.group(1), v.group(1), k.start(), v.end()])
        if not top:
            raise ValueError
        return out

    return table(True)


def text_find(tree, *path):
    node = [None, tree]
    for key in path:
        if not isinstance(node[1], list):
            return None
        node = next((n for n in node[1] if n[0].lower() == key.lower()), None)
        if node is None:
            return None
    return node


STEAM_KEYS = ("InstallConfigStore", "Software", "Valve", "Steam")


def text_load(path):
    s = read(path).decode("utf-8", "surrogateescape")
    try:
        tree = text_parse(s)
    except ValueError:
        tree = None
    return s, tree


def set_proton(s, tree, appid, tool):
    """Return config.vdf with this game's Proton version set, or removed (None)."""
    nl = "\r\n" if "\r\n" in s else "\n"
    steam = text_find(tree, *STEAM_KEYS)
    if steam is None:
        raise ValueError
    maps = text_find(tree, *(STEAM_KEYS + ("CompatToolMapping",)))
    old = text_find(tree, *(STEAM_KEYS + ("CompatToolMapping", appid)))
    if old:                                   # cut the old entry out, with its line
        a, b = s.rfind("\n", 0, old[2]) + 1, old[3] + 1
        b = s.find("\n", b) + 1 or len(s)
        s = s[:a] + s[b:]
        if tool is None:
            return s
        return set_proton(s, text_parse(s), appid, tool)
    if tool is None:
        return s

    def block(depth, key, body):
        t = "\t" * depth
        return t + '"%s"' % key + nl + t + "{" + nl + body + t + "}" + nl

    body = "".join("\t" * 6 + '"%s"\t\t"%s"' % kv + nl for kv in (("name", tool), ("config", ""), ("priority", "250")))
    new, at = block(5, appid, body), (maps or steam)[3]
    if not maps:
        new = block(4, "CompatToolMapping", new)
    at = s.rfind("\n", 0, at) + 1
    s = s[:at] + new + s[at:]
    if text_find(text_parse(s), *(STEAM_KEYS + ("CompatToolMapping", appid, "name")))[1] != tool:
        raise ValueError
    return s


# ------------------------------------------------------------------- Steam
def steam_running():
    if WINDOWS:
        try:
            out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq steam.exe", "/NH"],
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout
            return b"steam.exe" in out.lower()
        except OSError:
            return False
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            if read("/proc/%s/comm" % pid).strip() == b"steam":
                return True
        except OSError:
            pass
    return False


def find_steam(arg):
    if arg:
        found = [arg]
    elif WINDOWS:
        import winreg
        found = [os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), "Steam")]
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
                found.insert(0, os.path.normpath(winreg.QueryValueEx(k, "SteamPath")[0]))
        except OSError:
            pass
    else:
        found = [os.path.expanduser(p) for p in (
            "~/.local/share/Steam", "~/.steam/steam", "~/.steam/root",
            "~/.var/app/com.valvesoftware.Steam/.local/share/Steam",
            "~/.var/app/com.valvesoftware.Steam/data/Steam",
            "~/snap/steam/common/.local/share/Steam")]
    found = [os.path.realpath(p) for p in found if os.path.isdir(os.path.join(p, "userdata"))]
    if not found:
        raise PatchError("Steam was not found, or nobody has signed in to it yet.\n"
                         "Start Steam once and sign in, or use --steam to say where it is.")

    def used(p):
        try:
            return os.path.getmtime(os.path.join(p, "config", "loginusers.vdf"))
        except OSError:
            return 0
    return max(found, key=used)


def find_user(steam, arg):
    base = os.path.join(steam, "userdata")
    ids = [u for u in os.listdir(base) if u.isdigit() and u != "0" and os.path.isdir(os.path.join(base, u))]
    if arg:
        if arg not in ids:
            raise PatchError("There is no Steam account folder %s. Found: %s" % (arg, ", ".join(sorted(ids)) or "none"))
        return arg
    if not ids:
        raise PatchError("Nobody has signed in to Steam yet. Start Steam once and sign in.")
    try:
        tree = text_load(os.path.join(steam, "config", "loginusers.vdf"))[1]
        for u in text_find(tree or [], "users")[1]:
            recent = text_find(u[1], "MostRecent")
            acc = str(int(u[0]) - 76561197960265728)
            if recent and recent[1] == "1" and acc in ids:
                return acc
    except (OSError, TypeError, ValueError):
        pass

    def used(u):
        try:
            return os.path.getmtime(os.path.join(base, u, "config", "localconfig.vdf"))
        except OSError:
            return 0
    return max(ids, key=used)


def list_proton(steam):
    tools = {}
    for d in (os.path.join(steam, "compatibilitytools.d"), "/usr/share/steam/compatibilitytools.d",
              "/usr/local/share/steam/compatibilitytools.d"):
        for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            v = os.path.join(d, f, "compatibilitytool.vdf")
            if not os.path.isfile(v):
                continue
            for n in (text_find(text_load(v)[1] or [], "compatibilitytools", "compat_tools") or [0, []])[1]:
                if isinstance(n[1], list):
                    tools[n[0]] = (text_find(n[1], "display_name") or [0, n[0]])[1]
    tools.setdefault("proton_experimental", "Proton Experimental")
    return tools


def screen_size(drm="/sys/class/drm"):
    """Size of the largest connected screen, or 1920x1080 if it can't be read."""
    best = (0, 0)
    for d in os.listdir(drm) if os.path.isdir(drm) else []:
        try:
            if read(os.path.join(drm, d, "status")).strip() != b"connected":
                continue
            # The first mode is the screen's own; handheld screens list it sideways.
            m = re.match(rb"(\d+)x(\d+)", read(os.path.join(drm, d, "modes")))
            w, h = sorted(map(int, m.groups()), reverse=True)
        except (OSError, AttributeError):
            continue
        if w * h > best[0] * best[1]:
            best = (w, h)
    return best if best[0] else (1920, 1080)


def gamescope_options(steam):
    """The game only opens a tiny window by itself, so run it in Gamescope."""
    if WINDOWS:
        return ""
    if "com.valvesoftware.Steam" in steam or not shutil.which("gamescope"):
        print("Gamescope:     not found, so the game will run in a small window. After\n"
              "               installing Gamescope, run this again to play full screen.")
        return ""
    return "gamescope -W %d -H %d -f -- %%command%%" % screen_size()


def save(path, data, stamp):
    path = os.path.realpath(path)
    if os.path.isfile(path):
        shutil.copy2(path, "%s.backup-%s" % (path, stamp))
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    if os.path.isfile(path):
        shutil.copymode(path, tmp)
    os.replace(tmp, path)


# -------------------------------------------------------------------- main
def run(o):
    steam = find_steam(o.steam)
    if o.list_proton:
        for k, v in list_proton(steam).items():
            print("  %-32s %s" % (k, v))
        return
    game = os.path.abspath(find_game(o.game))
    exe = os.path.join(game, "high_macs_sim.exe")
    user = find_user(steam, o.user)
    if steam_running():
        raise PatchError("Steam is running. Close it completely (Steam > Exit), then run this again.\n"
                         "Steam would undo the change if it stayed open.")
    conf = os.path.join(steam, "userdata", user, "config")
    grid = os.path.join(conf, "grid")
    path = os.path.join(conf, "shortcuts.vdf")
    print("Game folder:   %s\nSteam folder:  %s\nSteam account: %s" % (game, steam, user))

    root = bin_parse(read(path)) if os.path.isfile(path) and os.path.getsize(path) else []
    if get(root, b"shortcuts") is None:
        root.append([0, b"shortcuts", []])
    games = get(root, b"shortcuts")[2]
    entry = find_entry(games, exe)
    quoted = os.fsencode('"%s"' % exe)
    new_id = struct.pack("<I", zlib.crc32(quoted + NAME.encode()) | 0x80000000)
    had = entry is not None
    if had:
        idf = get(entry[2], b"appid")
        raw = idf[2] if idf and idf[0] == 2 and idf[2] != b"\0" * 4 else new_id
    else:
        raw = new_id
    appid = str(struct.unpack("<I", raw)[0])

    cfg = os.path.join(steam, "config", "config.vdf")
    text = tree = None
    if not WINDOWS and os.path.isfile(cfg):
        text, tree = text_load(cfg)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    here = lambda f: read(os.path.join(HERE, "steam_art", f))

    if o.remove:
        if not had:
            raise PatchError("The game is not in this Steam library, so there is nothing to remove.")
        games.remove(entry)
        for i, g in enumerate(games):
            g[1] = str(i).encode()
        save(path, bin_build(root), stamp)
        for suffix, f in ART.items():        # only delete artwork this script put there
            p = os.path.join(grid, appid + suffix + os.path.splitext(f)[1])
            if os.path.isfile(p) and read(p) == here(f):
                os.remove(p)
        p = os.path.join(grid, appid + ".json")
        if os.path.isfile(p) and read(p) == LOGO_POSITION:
            os.remove(p)
        if tree and text_find(tree, *(STEAM_KEYS + ("CompatToolMapping", appid))):
            save(cfg, set_proton(text, tree, appid, None).encode("utf-8", "surrogateescape"), stamp)
        print("\nRemoved from your Steam library. The game itself was not touched.")
        return

    # Work everything out before writing anything.
    tool = None
    if not WINDOWS:
        if tree is not None and text_find(tree, *STEAM_KEYS):
            now = text_find(tree, *(STEAM_KEYS + ("CompatToolMapping", appid, "name")))
            default = text_find(tree, *(STEAM_KEYS + ("CompatToolMapping", "0", "name")))
            if o.proton:
                if o.proton not in list_proton(steam) and not o.proton.startswith("proton"):
                    raise PatchError("Proton version not found: %s (see --list-proton)" % o.proton)
                tool = o.proton
            elif not (now and now[1]):
                tool = default[1] if default and default[1] else "proton_experimental"
            if tool:
                text = set_proton(text, tree, appid, tool)
            else:
                print("Proton:        %s (already set)" % now[1])
        else:
            print("Proton:        could not be set; choose it yourself in Steam (see below)")

    os.makedirs(grid, exist_ok=True)
    kept, have = [], os.listdir(grid)
    for suffix, f in ART.items():
        stem, ext = appid + suffix, os.path.splitext(f)[1]
        old = [x for x in have if os.path.splitext(x)[0] == stem and not x.endswith(".json")]
        if old and not o.replace_art and any(read(os.path.join(grid, x)) != here(f) for x in old):
            kept.append(f)
            continue
        for x in old:
            os.remove(os.path.join(grid, x))
        shutil.copyfile(os.path.join(HERE, "steam_art", f), os.path.join(grid, stem + ext))
    if "logo.png" not in kept and (o.replace_art or appid + ".json" not in have):
        with open(os.path.join(grid, appid + ".json"), "wb") as f:
            f.write(LOGO_POSITION)

    now = get(entry[2], b"LaunchOptions") if had else None
    if o.launch_options is not None:
        launch = os.fsencode(o.launch_options)
    elif now and now[2]:
        launch = now[2]                      # never touch options the user has set
    else:
        launch = os.fsencode(gamescope_options(steam))

    icon = os.fsencode(os.path.join(grid, appid + "_icon.png"))
    if had:
        put(entry[2], 2, b"appid", raw)
        put(entry[2], 1, b"LaunchOptions", launch)
        it = get(entry[2], b"icon")
        if o.replace_art or not (it and it[2]):
            put(entry[2], 1, b"icon", icon)
    else:
        zero = b"\0" * 4
        games.append([0, str(len(games)).encode(), [
            [2, b"appid", raw], [1, b"AppName", NAME.encode()], [1, b"Exe", quoted],
            [1, b"StartDir", os.fsencode('"%s"' % game)], [1, b"icon", icon],
            [1, b"ShortcutPath", b""], [1, b"LaunchOptions", launch], [2, b"IsHidden", zero],
            [2, b"AllowDesktopConfig", b"\1\0\0\0"], [2, b"AllowOverlay", b"\1\0\0\0"],
            [2, b"OpenVR", zero], [2, b"Devkit", zero], [1, b"DevkitGameID", b""],
            [2, b"DevkitOverrideAppID", zero], [2, b"LastPlayTime", zero],
            [1, b"FlatpakAppID", b""], [0, b"tags", []]]])
    save(path, bin_build(root), stamp)
    if tool:
        save(cfg, text.encode("utf-8", "surrogateescape"), stamp)
        print("Proton:        " + tool)
    if launch:
        print("Launch option: " + os.fsdecode(launch))
    if kept:
        print("Artwork you had already set was kept. Use --replace-art to replace it.")
    print("\nDone. " + ("The game was already in your library; its entry is now set up."
                        if had else "Start Steam and look for %s." % NAME))
    if not WINDOWS:
        print("To change these: right-click the game in Steam > Properties.")
        if "com.valvesoftware.Steam" in steam and not game.startswith(steam):
            print("Your Steam is the Flatpak version. If the game does not start, give Steam access\n"
                  "to its folder:  flatpak override --user --filesystem=\"%s\" com.valvesoftware.Steam" % game)


def can_add(game):
    """True if Steam is here and the game is not in its library yet."""
    try:
        steam = find_steam(None)
        path = os.path.join(steam, "userdata", find_user(steam, None), "config", "shortcuts.vdf")
        if not os.path.isfile(path) or not os.path.getsize(path):
            return True
        games = get(bin_parse(read(path)), b"shortcuts")
        return not (games and find_entry(games[2], os.path.join(game, "high_macs_sim.exe")))
    except (PatchError, OSError):
        return False


def add(game):
    run(parser().parse_args([game]))


def parser():
    a = argparse.ArgumentParser(description="Add HIGH-MACS Simulator to your Steam library, with artwork.")
    a.add_argument("game", nargs="?", metavar="GAME_FOLDER")
    a.add_argument("--proton", metavar="NAME", help="Linux: Proton version to use")
    a.add_argument("--list-proton", action="store_true", help="Linux: show the Proton versions found")
    a.add_argument("--launch-options", metavar="TEXT", help='set these launch options ("" for none)')
    a.add_argument("--replace-art", action="store_true", help="replace artwork you have already set")
    a.add_argument("--user", metavar="ID", help='Steam account folder name in "userdata"')
    a.add_argument("--steam", metavar="FOLDER", help="where Steam is installed")
    a.add_argument("--remove", action="store_true", help="take the game out of the library again")
    return a


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    try:
        run(parser().parse_args())
    except (PatchError, OSError) as e:
        print("\nERROR: %s" % e)
        return 1
    except ValueError:
        print("\nERROR: Steam's config.vdf has an unexpected format.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
