"""computer's eyes: pictures, what changed in them, when the screen is still, and the words on it."""

import csv
import io
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, GLib  # noqa: E402
from say import Stop  # noqa: E402

SIDE, AREA = 1280, 1280 * 720  # of a picture: what one costs grows with its area
BLOCK = 16
ZOOM = 1.5  # of what tesseract reads: letters on a screen are small for it


class Frame:
    """A part of the screen as it was: RGB bytes, and where it is.

    In the screen's own pixels, `density` of them to one of sway's: grim takes ten times
    as long when it has to scale, so that is done here, and only for what is shown or read.
    """

    def __init__(self, region, density):
        left, top, width, height = region
        self.region, self.density = region, density
        done = subprocess.run(
            ["grim", "-s", f"{density:.6f}", "-g", f"{left},{top} {width}x{height}", "-t", "ppm", "-"], capture_output=True
        )
        if done.returncode:
            raise Stop(f"no picture: {done.stderr.decode().strip()}")
        _, size, _, self.data = done.stdout.split(b"\n", 3)
        self.width, self.height = map(int, size.split())
        self.row = self.width * 3

    def rows(self, other):
        """The rows that differ from another frame of the same part."""
        if self.data == other.data:
            return []
        a, b, n = memoryview(self.data), memoryview(other.data), self.row
        return [y for y in range(self.height) if a[y * n : y * n + n] != b[y * n : y * n + n]]

    def same(self, other, pixels=600):
        """Nearly: a blinking text cursor is a few pixels."""
        if self.region != other.region or self.density != other.density:
            return False
        count, pixels = 0, pixels * self.density**2
        for y in self.rows(other):
            a, b = (f.data[y * self.row : (y + 1) * self.row] for f in (self, other))
            count += sum(a[i : i + 3] != b[i : i + 3] for i in range(0, self.row, 3))
            if count > pixels:
                return False
        return True

    def changed(self, other):
        """The box around what differs: left, top, width, height; None if nothing does."""
        if self.same(other, 60):
            return None
        rows = self.rows(other)
        step, first, last = BLOCK * 3, self.row, 0
        for y in rows:
            a, b = (f.data[y * self.row : (y + 1) * self.row] for f in (self, other))
            hit = [i for i in range(0, self.row, step) if a[i : i + step] != b[i : i + step]]
            first, last = min(first, hit[0]), max(last, hit[-1] + step)


        def room(start, stop, most, least):
            """Some of what is around it, so that one can tell what it is."""
            pad = max(24, (least - (stop - start)) // 2)
            start, stop = max(0, start - pad), min(most, stop + pad)
            return start, stop - start

        left, width = room(first // 3, last // 3, self.width, 320)
        top, height = room(rows[0], rows[-1] + 1, self.height, 160)
        return left, top, width, height

    def scaled(self, scale, box=None):
        """A part of it as a pixbuf, `scale` pixels to one of sway's."""
        pixels = GdkPixbuf.Pixbuf.new_from_bytes(
            GLib.Bytes.new(self.data), GdkPixbuf.Colorspace.RGB, False, 8, self.width, self.height, self.row
        )
        if box:
            pixels = pixels.new_subpixbuf(*box)
        by = scale / self.density
        if by == 1:
            return pixels
        size = (max(1, round(n * by)) for n in (pixels.get_width(), pixels.get_height()))
        return pixels.scale_simple(*size, GdkPixbuf.InterpType.BILINEAR)


def jpeg(pixels):
    for quality in ("75", "50", "30"):
        data = pixels.save_to_bufferv("jpeg", ["quality"], [quality])[1]
        if len(data) < 250_000:
            break
    return data


def fit(width, height, most):
    """The scale at which a part of the screen makes a picture that is not too dear."""
    return min(most, SIDE / max(width, height), (AREA / (width * height)) ** 0.5)


def settle(region, density, check, limit):
    """Wait until the screen is still; False if it never is."""
    end = time.monotonic() + limit
    before, still = Frame(region, density), 0
    while time.monotonic() < end:
        time.sleep(0.06)
        check()
        now = Frame(region, density)
        still = still + 1 if now.same(before) else 0
        if still == 2:
            return True
        before = now
    return False


def ocr(region, density):
    """The words on a part of the screen: lines of (word, left, top, width, height), screen positions."""
    left, top, _, height = region
    pixels = Frame(region, density).scaled(ZOOM)
    data, row, width = pixels.get_pixels(), pixels.get_rowstride(), pixels.get_width()
    # strips beside each other in time: tesseract itself hardly uses a second core.
    # They overlap by more than a line, so that each line is whole in one of them
    count = max(1, min(os.cpu_count() - 1, height // 100))
    strip, lap = -(-height // count), 30

    def read(i):
        start, stop = max(0, i * strip - lap), min(height, (i + 1) * strip + lap)
        first, last = round(start * ZOOM), min(pixels.get_height(), round(stop * ZOOM))
        part = b"".join(data[y * row : y * row + width * 3] for y in range(first, last))
        if not part or part == part[:3] * (len(part) // 3):  # nothing on it
            return []
        sample = part[1 :: 3 * 101]
        if sum(sample) < 110 * len(sample):  # it reads dark on light better
            part = part.translate(bytes(range(255, -1, -1)))
        done = subprocess.run(
            # German alone reads English too, faster and better than both together
            ["tesseract", "-", "-", "-l", "deu", "--psm", "11", "--dpi", "144", "tsv"],
            input=b"P6\n%d %d\n255\n" % (width, last - first) + part,
            capture_output=True, env=os.environ | {"OMP_THREAD_LIMIT": "1"},
        )  # fmt: skip
        if done.returncode:
            raise Stop("cannot read the text on the screen: " + done.stderr.decode().strip()[-200:])
        lines = {}
        for r in csv.DictReader(io.StringIO(done.stdout.decode()), delimiter="\t", quoting=csv.QUOTE_NONE):
            if r["level"] != "5" or float(r["conf"]) < 40 or not r["text"].strip():
                continue
            x, y, w, h = (round(int(r[k]) / ZOOM) for k in ("left", "top", "width", "height"))
            lines.setdefault((r["block_num"], r["par_num"], r["line_num"]), []).append((r["text"], left + x, top + start + y, w, h))
        # by the line's middle, not each word's: the other strip has the rest
        middles = ((line, sum(w[2] + w[4] / 2 for w in line) / len(line) - top) for line in lines.values())
        return [line for line, middle in middles if i * strip <= middle < (i + 1) * strip]

    with ThreadPoolExecutor(count) as pool:
        found = [line for part in pool.map(read, range(count)) for line in part]
    return sorted(found, key=lambda line: (line[0][2] // 8, line[0][1]))
