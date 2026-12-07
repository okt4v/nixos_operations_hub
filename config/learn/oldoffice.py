"""The text of old Word and PowerPoint files (.doc, .ppt: 97 to 2003). Both are a little file system (OLE) with the text in one stream."""

import re
import struct

END = 0xFFFFFFFA  # from here on a sector number means "no more"


def streams(data):
    """{name: bytes} of an OLE file."""
    if data[:8] != bytes.fromhex("d0cf11e0a1b11ae1"):
        raise ValueError("not an old Office file")
    big, small = 1 << struct.unpack_from("<H", data, 30)[0], 1 << struct.unpack_from("<H", data, 32)[0]
    first_dir, _sig, cutoff, first_mini, _n, first_difat, _m = struct.unpack_from("<7I", data, 48)
    sector = lambda i: data[(i + 1) * big:(i + 2) * big]  # noqa: E731
    ints = lambda b: struct.unpack(f"<{len(b) // 4}I", b[:len(b) // 4 * 4])  # noqa: E731
    fats, seen = list(ints(data[76:512])), set()
    while first_difat < END and first_difat not in seen:
        seen.add(first_difat)
        *more, first_difat = ints(sector(first_difat))
        fats += more
    fat = [x for i in fats if i < END for x in ints(sector(i))]

    def chain(i, table, piece):
        out, been = [], set()
        while i < END and i < len(table) and i not in been:
            been.add(i)
            out.append(piece(i))
            i = table[i]
        return b"".join(out)

    entries, mini_fat = chain(first_dir, fat, sector), ints(chain(first_mini, fat, sector))
    out, mini = {}, b""
    for o in range(0, len(entries) - 127, 128):
        e = entries[o:o + 128]
        name, kind = e[:max(0, struct.unpack_from("<H", e, 64)[0] - 2)].decode("utf-16-le", "replace"), e[66]
        start, size = struct.unpack_from("<2I", e, 116)
        if kind == 5:
            mini = chain(start, fat, sector)
        elif kind == 2 and name not in out:
            out[name] = (chain(start, fat, sector) if size >= cutoff else chain(start, mini_fat, lambda i: mini[i * small:(i + 1) * small]))[:size]
    return out


def doc(data):
    """Word keeps the text in pieces, each in one or two bytes a letter."""
    st = streams(data)
    w = st["WordDocument"]
    flags = struct.unpack_from("<H", w, 10)[0]
    if flags & 0x100:
        raise ValueError("the file has a password")
    table = st["1Table" if flags & 0x200 else "0Table"]
    at, size = struct.unpack_from("<2I", w, 0x1A2)
    clx, i = table[at:at + size], 0
    while clx[i] == 1:
        i += 3 + struct.unpack_from("<H", clx, i + 1)[0]
    plc = clx[i + 5:i + 5 + struct.unpack_from("<I", clx, i + 1)[0]]
    n = (len(plc) - 4) // 12
    cps, out = struct.unpack_from(f"<{n + 1}I", plc), []
    for k in range(n):
        fc, chars = struct.unpack_from("<I", plc, 4 * (n + 1) + 8 * k + 2)[0], cps[k + 1] - cps[k]
        if fc & 0x40000000:
            fc = (fc & 0x3FFFFFFF) // 2
            out.append(w[fc:fc + chars].decode("cp1252", "replace"))
        else:
            out.append(w[fc:fc + 2 * chars].decode("utf-16-le", "replace"))
    text = "".join(out)[:struct.unpack_from("<I", w, 0x4C)[0] or None]  # the main text; after it come notes and headers
    for _ in range(5):  # fields: the instruction goes, what it shows stays (they can be in each other)
        text = re.sub(r"\x13[^\x13\x14\x15]*(?:\x14([^\x13\x15]*))?\x15", lambda m: m.group(1) or "", text)
    return clean(text)


def ppt(data):
    """PowerPoint: records in records; two kinds of them hold text."""
    b, out = streams(data)["PowerPoint Document"], []

    def walk(i, end):
        while i + 8 <= end:
            ver, kind, size = struct.unpack_from("<HHI", b, i)
            body, i = i + 8, i + 8 + size
            if kind == 0x0FA0:
                out.append(b[body:min(i, end)].decode("utf-16-le", "replace"))
            elif kind == 0x0FA8:
                out.append(b[body:min(i, end)].decode("cp1252", "replace"))
            elif ver & 15 == 15 and kind != 0x03F8:  # not the master slides ("click to edit")
                walk(body, min(i, end))

    walk(0, len(b))
    return clean("\n\n".join(dict.fromkeys(out)))


def clean(t):
    t = re.sub(r"[\r\x0b\x0c]", "\n", t).replace("\x07", "\t").replace("\x1e", "-").replace("\x1f", "")
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[\x00-\x08\x0e-\x1f]", "", t)).strip()
