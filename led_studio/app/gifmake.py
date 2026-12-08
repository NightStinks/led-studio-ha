"""Animated GIFs for WLED's "Image" effect, written without any library.

A WLED strip that should play an effect by itself gets it as a GIF one pixel high and as wide as the strip has
LEDs, one GIF frame per frame of the effect. Colours are kept exactly: every frame carries its own colour table of
just the colours it uses (a strip of a few hundred LEDs never needs more than 256), unless the whole effect fits
in one table, which is then shared.
"""
import struct


def _lzw(indices, min_size):
    """GIF's variable-length LZW, the same way the classic encoders do it."""
    clear, eoi = 1 << min_size, (1 << min_size) + 1
    out, acc, nacc = bytearray(), 0, 0
    state = {"bits": min_size + 1, "max": (1 << (min_size + 1)) - 1, "free": eoi + 1, "clear": False}

    def emit(code):
        nonlocal acc, nacc
        acc |= code << nacc
        nacc += state["bits"]
        while nacc >= 8:
            out.append(acc & 0xFF)
            acc >>= 8
            nacc -= 8
        if state["clear"]:
            state["bits"], state["clear"] = min_size + 1, False
            state["max"] = (1 << state["bits"]) - 1
        elif state["free"] > state["max"] and state["bits"] < 12:
            state["bits"] += 1
            state["max"] = 4096 if state["bits"] == 12 else (1 << state["bits"]) - 1

    table = {}
    emit(clear)
    ent = indices[0]
    for c in indices[1:]:
        key = (ent << 8) | c
        if key in table:
            ent = table[key]
            continue
        emit(ent)
        ent = c
        if state["free"] < 4096:
            table[key] = state["free"]
            state["free"] += 1
        else:
            table.clear()
            state["free"], state["clear"] = eoi + 1, True
            emit(clear)
    emit(ent)
    emit(eoi)
    if nacc:
        out.append(acc & 0xFF)
    blocks = bytearray()
    for i in range(0, len(out), 255):
        chunk = out[i:i + 255]
        blocks += bytes([len(chunk)]) + chunk
    return bytes(blocks) + b"\x00"


def _table(colours):
    """A colour table holding these colours, padded to a power of two; and its size field."""
    size = 1
    while (1 << size) < max(2, len(colours)):
        size += 1
    data = b"".join(bytes(c) for c in colours) + b"\x00\x00\x00" * ((1 << size) - len(colours))
    return data, size - 1


def make(frames, width, centiseconds):
    """frames: each width*3 bytes of red, green, blue. Returns the GIF, looping for ever."""
    frames = [bytes(f) for f in frames]
    every = sorted({f[i:i + 3] for f in frames for i in range(0, width * 3, 3)})
    shared = every if len(every) <= 256 else None
    out = bytearray(b"GIF89a" + struct.pack("<HH", width, 1))
    if shared:
        table, bits = _table(shared)
        out += bytes([0x80 | 0x70 | bits, 0, 0]) + table
        lookup = {c: i for i, c in enumerate(shared)}
    else:
        out += bytes([0x70, 0, 0])
    out += b"\x21\xFF\x0BNETSCAPE2.0\x03\x01\x00\x00\x00"           # loop for ever
    for f in frames:
        pixels = [f[i:i + 3] for i in range(0, width * 3, 3)]
        # graphic control: no disposal needed (every frame covers the whole strip), the frame's delay
        out += b"\x21\xF9\x04\x04" + struct.pack("<H", centiseconds) + b"\x00\x00"
        out += b"\x2C" + struct.pack("<HHHH", 0, 0, width, 1)
        if shared:
            out += b"\x00"
            indices, colours = [lookup[p] for p in pixels], len(shared)
        else:
            mine = sorted(set(pixels))
            table, bits = _table(mine)
            out += bytes([0x80 | bits]) + table
            own = {c: i for i, c in enumerate(mine)}
            indices, colours = [own[p] for p in pixels], len(mine)
        min_size = 2
        while (1 << min_size) < colours:
            min_size += 1
        out += bytes([min_size]) + _lzw(indices, min_size)
    out += b"\x3B"
    return bytes(out)
