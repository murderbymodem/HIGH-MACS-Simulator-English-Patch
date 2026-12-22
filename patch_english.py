#!/usr/bin/env python3
"""HIGH-MACS Simulator v1.0.5 - unofficial English translation patcher.

Usage:  python3 patch_english.py [GAME_FOLDER]             apply the patch
        python3 patch_english.py --restore [GAME_FOLDER]   go back to Japanese

Needs Python 3.6 or newer and nothing else. Works on Windows and Linux.
"""
import hashlib, json, os, shutil, struct, sys, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
BACKUP = "japanese_backup"
KEY = bytes.fromhex("b9f4d8aba9e9ad143a2a328b")      # XOR key of res.dxa


class PatchError(Exception):
    pass


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    with open(path, "rb") as f:
        return f.read()


def write(path, data):
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def xor(a, b):
    return (int.from_bytes(a, "little") ^ int.from_bytes(b, "little")).to_bytes(len(a), "little")


def dxa_xor(data, pos):
    """res.dxa is XORed with a 12-byte key, by absolute file position."""
    k = KEY[pos % 12:] + KEY[:pos % 12]
    return xor(data, (k * (len(data) // 12 + 1))[:len(data)])


# --------------------------------------------------------------- executable
def patch_exe(d, info):
    """Put the English strings in a new section and repoint every reference.
    The relocation table lists every address in the program, so nothing has to
    be guessed and strings can be longer than the originals."""
    d = bytearray(d)
    pe = struct.unpack_from("<I", d, 0x3C)[0]
    nsec, optsize = struct.unpack_from("<H", d, pe + 6)[0], struct.unpack_from("<H", d, pe + 20)[0]
    opt = pe + 24
    base, salign, falign = struct.unpack_from("<3I", d, opt + 28)
    sect = opt + optsize
    secs = []
    for i in range(nsec):
        vs, va, rs, ro = struct.unpack_from("<4I", d, sect + i * 40 + 8)
        secs.append((va, max(vs, rs), ro, rs))
    if sect + (nsec + 1) * 40 > struct.unpack_from("<I", d, opt + 60)[0]:
        raise PatchError("no room for another section header")

    def off(rva):
        for va, size, ro, rs in secs:
            if va <= rva < va + size:
                return ro + rva - va
        raise PatchError("bad address in relocation table")

    up = lambda v, a: (v + a - 1) // a * a
    new_va = up(max(va + size for va, size, _, _ in secs), salign)
    new_off = up(len(d), falign)
    blob, addr = bytearray(), {}

    def place(text):
        if text not in addr:
            addr[text] = base + new_va + len(blob)
            blob.extend(text.encode("ascii") + b"\0")
        return addr[text]

    strings = {int(k): v for k, v in info["strings"].items()}
    sites = {int(k): v for k, v in info["sites"].items()}
    lengths = {int(k): v for k, v in info["lengths"].items()}
    rva, size = struct.unpack_from("<2I", d, opt + 96 + 5 * 8)
    p = off(rva)
    end, done = p + size, 0
    while p < end:
        page, bs = struct.unpack_from("<2I", d, p)
        if not bs:
            break
        for q in range(p + 8, p + bs, 2):
            e = struct.unpack_from("<H", d, q)[0]
            if e >> 12 != 3:
                continue
            o = off(page + (e & 0xFFF))
            v = struct.unpack_from("<I", d, o)[0]
            text = sites.get(o, strings.get(v))
            if text is None:
                continue
            struct.pack_into("<I", d, o, place(text))
            if o in lengths:                 # "push length" just before it
                if d[o - 3] != 0x6A or d[o - 2] != lengths[o] or len(text) > 127:
                    raise PatchError("unexpected code near a string")
                d[o - 2] = len(text)
            done += 1
        p += bs
    if done != info["count"]:
        raise PatchError("expected %d text references, found %d" % (info["count"], done))
    raw = bytes(blob).ljust(up(len(blob), falign), b"\0")
    d.extend(b"\0" * (new_off - len(d)))
    d.extend(raw)
    struct.pack_into("<8s6I2HI", d, sect + nsec * 40, b".entext", len(blob), new_va,
                     len(raw), new_off, 0, 0, 0, 0, 0x40000040)
    struct.pack_into("<H", d, pe + 6, nsec + 1)
    struct.pack_into("<I", d, opt + 56, up(new_va + len(blob), salign))
    struct.pack_into("<I", d, opt + 64, 0)
    return bytes(d)


# ------------------------------------------------------------------ scripts
def patch_script(d, table):
    out = []
    for line in d.split(b"\n"):
        if not line.startswith((b"//", b"#")):
            a, b = line.find(b'"'), line.rfind(b'"')
            if 0 <= a < b and line[a + 1:b] in table:
                line = line[:a + 1] + table[line[a + 1:b]] + line[b:]
        out.append(line)
    return b"\n".join(out)


# ------------------------------------------------------------------- images
def png_chunks(d):
    p, out = 8, []
    while p < len(d):
        n = struct.unpack_from(">I", d, p)[0]
        out.append((d[p + 4:p + 8], d[p + 8:p + 8 + n]))
        p += n + 12
    return out


def png_build(chunks):
    out = [b"\x89PNG\r\n\x1a\n"]
    for t, c in chunks:
        out.append(struct.pack(">I", len(c)) + t + c + struct.pack(">I", zlib.crc32(t + c) & 0xFFFFFFFF))
    return b"".join(out)


def unfilter(raw, stride, bpp):
    out, prev, p = bytearray(), bytearray(stride), 0
    while p < len(raw):
        f, row = raw[p], bytearray(raw[p + 1:p + 1 + stride])
        p += stride + 1
        if f == 1:
            for i in range(bpp, stride):
                row[i] = (row[i] + row[i - bpp]) & 255
        elif f == 2:
            row = bytearray((x + y) & 255 for x, y in zip(row, prev))
        elif f == 3:
            for i in range(stride):
                row[i] = (row[i] + (((row[i - bpp] if i >= bpp else 0) + prev[i]) >> 1)) & 255
        elif f == 4:
            for i in range(stride):
                a, c = (row[i - bpp], prev[i - bpp]) if i >= bpp else (0, 0)
                b = prev[i]
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                row[i] = (row[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        out += row
        prev = row
    return out


def patch_png(d, delta):
    """delta is the XOR between the original and the translated pixel data."""
    ch = png_chunks(d)
    w, h, depth, ctype, _, _, inter = struct.unpack(">2I5B", ch[0][1])
    if inter:
        raise PatchError("unexpected image format")
    raw = zlib.decompress(b"".join(c for t, c in ch if t == b"IDAT"))
    if ctype == 3:                                    # palette -> RGB
        pal = next(c for t, c in ch if t == b"PLTE").ljust(768, b"\0")
        stride = (w * depth + 7) // 8
        px = bytes(unfilter(raw, stride, 1))
        if depth < 8:
            n, m, rows = 8 // depth, (1 << depth) - 1, []
            for y in range(h):
                r = px[y * stride:(y + 1) * stride]
                rows.append(bytes((b >> (8 - depth * (k + 1))) & m for b in r for k in range(n))[:w])
            px = b"".join(rows)
        rgb = bytearray(w * h * 3)
        for k in range(3):
            rgb[k::3] = px.translate(bytes(pal[k::3]))
        raw = b"".join(b"\0" + bytes(rgb[y * w * 3:(y + 1) * w * 3]) for y in range(h))
        ch[0] = (b"IHDR", struct.pack(">2I5B", w, h, 8, 2, 0, 0, 0))
    if len(raw) != len(delta):
        raise PatchError("unexpected image size")
    data = zlib.compress(xor(raw, delta), 9)
    out, placed = [], False
    for t, c in ch:
        if t == b"IDAT":
            if not placed:
                out.append((t, data))
                placed = True
        elif t not in (b"PLTE", b"tRNS", b"bKGD", b"hIST", b"sBIT") or ctype != 3:
            out.append((t, c))
    return png_build(out)


# ------------------------------------------------------------------ archive
def lz_unpack(s):
    size, end, key = struct.unpack_from("<IIB", s)
    p, out, k = 9, bytearray(), bytes([key])
    while p < end:
        q = s.find(k, p, end)
        if q < 0:
            out += s[p:end]
            break
        out += s[p:q]
        c, p = s[q + 1], q + 2
        if c == key:
            out.append(key)
            continue
        if c > key:
            c -= 1
        n = c >> 3
        if c & 4:
            n |= s[p] << 5
            p += 1
        n += 4
        w = (c & 3) + 1
        dist = int.from_bytes(s[p:p + w], "little") + 1
        p += w
        a = len(out) - dist
        while n > 0:
            part = out[a:a + min(n, len(out) - a)]
            out += part
            n -= len(part)
    if len(out) != size:
        raise PatchError("could not unpack a file from res.dxa")
    return bytes(out)


def patch_dxa(enc, images, progress):
    """Translated images are added after the existing data, followed by the
    archive's index with those entries repointed."""
    hdr = bytearray(dxa_xor(enc[:24], 0))
    magic, ver, hsize, start, names, files, dirs = struct.unpack("<2sH5I", hdr)
    if magic != b"DX" or ver != 3:
        raise PatchError("unexpected res.dxa format")
    index = bytearray(dxa_xor(enc[names:], names))
    todo, body, pos = dict(images), [], names

    def name(o):
        o += 4 + struct.unpack_from("<H", index, o)[0] * 4
        return index[o:index.index(0, o)].decode("cp932")

    def walk(at, path):
        nonlocal pos
        num, first = struct.unpack_from("<2I", index, dirs + at + 8)
        for i in range(num):
            o = files + first + i * 44
            nm, attr = struct.unpack_from("<2I", index, o)
            addr, size, packed = struct.unpack_from("<3I", index, o + 32)
            full = path + name(nm)
            if attr & 16:
                walk(addr, full + "/")
            elif full in todo:
                n = size if packed == 0xFFFFFFFF else packed
                d = dxa_xor(enc[start + addr:start + addr + n], start + addr)
                if packed != 0xFFFFFFFF:
                    d = lz_unpack(d)
                new = patch_png(d, zlib.decompress(todo.pop(full)))
                progress()
                struct.pack_into("<3I", index, o + 32, pos - start, len(new), 0xFFFFFFFF)
                new += b"\0" * (-len(new) % 4)
                body.append(dxa_xor(new, pos))
                pos += len(new)

    walk(0, "")
    if todo:
        raise PatchError("not found in res.dxa: " + ", ".join(sorted(todo)))
    struct.pack_into("<I", hdr, 12, pos)
    return dxa_xor(bytes(hdr), 0) + enc[24:names] + b"".join(body) + dxa_xor(bytes(index), pos)


# --------------------------------------------------------------------- main
def load_data():
    d = read(os.path.join(HERE, "english.dat"))
    n = struct.unpack_from("<I", d)[0]
    info = json.loads(zlib.decompress(d[4:4 + n]).decode("utf-8"))
    base, images = 4 + n, {}
    for path, (o, size) in info["images"].items():
        images[path] = d[base + o:base + o + size]
    return info, images


def find_game(arg):
    for c in ([arg] if arg else [os.getcwd(), HERE, os.path.dirname(HERE)]):
        if os.path.isfile(c):
            c = os.path.dirname(os.path.abspath(c))
        for g in (c, os.path.join(c, "high_macs_sim_v105")):
            if os.path.isfile(os.path.join(g, "high_macs_sim.exe")):
                return g
    raise PatchError("high_macs_sim.exe was not found.\n"
                     "Put this folder inside the game folder, or give the game folder as an argument.")


def local(root, rel):
    return os.path.join(root, *rel.split("/"))


def restore(game):
    bak = os.path.join(game, BACKUP)
    if not os.path.isdir(bak):
        raise PatchError("There is no backup in this folder, so there is nothing to restore.")
    for dp, _, fs in os.walk(bak):
        for f in fs:
            src = os.path.join(dp, f)
            dst = os.path.join(game, os.path.relpath(src, bak))
            shutil.copy2(src, dst + ".tmp")
            os.replace(dst + ".tmp", dst)
    shutil.rmtree(bak)
    print("The Japanese version has been restored.")


def apply(game):
    info, images = load_data()
    print("Game folder: " + game)
    src = {}
    for rel, want in info["files"].items():
        # After an earlier run, always start again from the untouched originals.
        for p in (local(os.path.join(game, BACKUP), rel), local(game, rel)):
            if os.path.isfile(p):
                src[rel] = read(p)
                break
        else:
            raise PatchError("Missing file: " + rel)
        if sha(src[rel]) != want:
            raise PatchError("%s is not the original file from version 1.0.5.\n"
                             "Nothing was changed. Unpack a fresh copy of the game and try again." % rel)
    table = {k.encode("cp932"): v.encode("ascii") for k, v in info["script"].items()}
    out, n = {}, [0]

    def progress():
        n[0] += 1
        if n[0] % 10 == 0 or n[0] == len(images):
            print("\r  images: %d/%d" % (n[0], len(images)), end="", flush=True)

    print("Translating text...")
    for rel in src:
        if rel.endswith(".sen"):
            out[rel] = patch_script(src[rel], table)
    out["high_macs_sim.exe"] = patch_exe(src["high_macs_sim.exe"], info["exe"])
    print("Translating images...")
    out["res.dxa"] = patch_dxa(src["res.dxa"], images, progress)
    print("\nSaving (the originals are kept in %s)..." % BACKUP)
    for rel in src:
        b = local(os.path.join(game, BACKUP), rel)
        if not os.path.isfile(b):
            os.makedirs(os.path.dirname(b), exist_ok=True)
            write(b, src[rel])
    for rel, d in out.items():
        write(local(game, rel), d)
    print("Done. Start the game as usual.")


def offer_steam(game):
    """Ask whether to add the game to Steam too. The patch is already done here,
    so nothing that goes wrong in this step counts as a failure."""
    script = "add_to_steam_windows.bat" if os.name == "nt" else "./add_to_steam_linux.sh"
    later = "You can add the game to Steam later with " + script
    if not (sys.stdin and sys.stdin.isatty()):
        print(later)
        return
    sys.modules.setdefault("patch_english", sys.modules[__name__])
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    try:
        import add_to_steam as steam
        if not steam.can_add(game):              # no Steam, or already in the library
            return
        ask = "\nAdd the game to your Steam library as well, with artwork? [y/n] "
        while True:
            answer = input(ask).strip().lower()
            if answer in ("n", "no"):
                print(later)
                return
            if answer in ("y", "yes"):
                break
        while steam.steam_running():
            print("\nSteam is running. Close it completely first (Steam > Exit).")
            if input("Press Enter when it is closed, or type n to skip: ").strip().lower() in ("n", "no"):
                print(later)
                return
        print()
        steam.add(game)
    except (EOFError, KeyboardInterrupt):
        print("\n" + later)
    except (PatchError, OSError, ValueError, ImportError) as e:
        print("\nThe translation is installed, but the game could not be added to Steam:\n%s" % e)


def main():
    if hasattr(sys.stdout, "reconfigure"):      # folder names the console can't show
        sys.stdout.reconfigure(errors="replace")
    args = sys.argv[1:]
    if "-h" in args or "--help" in args:
        print(__doc__)
        return 0
    undo = "--restore" in args
    args = [a for a in args if a != "--restore"]
    try:
        game = find_game(args[0] if args else None)
        if undo:
            restore(game)
        else:
            apply(game)
            offer_steam(game)
    except (PatchError, OSError) as e:
        print("\nERROR: %s" % e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
