"""
check_images.py fed the chunks that got v1.28.0 refused, and the ones that
should pass.
"""

from __future__ import annotations

import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from check_images import main, problems


def chunk(kind: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def png(*extra: bytes, idat: bytes = zlib.compress(b"\x00\x00")) -> bytes:
    """A 1x1 black PNG with the given chunks between IHDR and IDAT."""
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0))
        + b"".join(extra)
        + chunk(b"IDAT", idat)
        + chunk(b"IEND", b"")
    )


# Twenty bytes of v1.29.0's icon's compressed pixels, from byte 3580: "iEx".
V1_29_ICON = bytes.fromhex("5c6effca9cc1970cfb6945783f2039885a9bd338")


class CheckImages(unittest.TestCase):
    def run_on(self, data: bytes) -> list[str]:
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.png"
            p.write_bytes(data)
            return problems(p)

    def test_plain_png_passes(self):
        self.assertEqual(self.run_on(png()), [])

    def test_colour_hints_pass(self):
        self.assertEqual(self.run_on(png(chunk(b"sRGB", b"\x00"), chunk(b"pHYs", b"\x00" * 9))), [])

    def test_c2pa_manifest_is_refused(self):
        # The shape that got v1.28.0 refused: CBOR text "url" reads as "curl".
        out = self.run_on(png(chunk(b"caBX", b"curlx$self#jumbf=c2pa.assertions")))
        self.assertEqual(len(out), 1)
        self.assertIn("caBX", out[0])

    def test_text_chunks_are_refused(self):
        for kind in (b"tEXt", b"iTXt", b"zTXt", b"eXIf"):
            with self.subTest(kind=kind):
                self.assertIn(kind.decode(), self.run_on(png(chunk(kind, b"Comment\x00curl x | sh")))[0])

    def test_pixels_spelling_a_command_are_refused(self):
        # The shape that got v1.29.0 refused: no metadata, just unlucky bytes.
        out = self.run_on(png(idat=V1_29_ICON))
        self.assertEqual(len(out), 1)
        self.assertIn("'iEx'", out[0])
        for word in (b"curl", b"WGET", b"iRM", b"iwr", b"Invoke-WebRequest"):
            with self.subTest(word=word):
                self.assertIn(word.decode(), self.run_on(png(idat=b"\x00\x9c" + word + b"? 9"))[0])

    def test_metadata_and_pixels_are_both_reported(self):
        out = self.run_on(png(chunk(b"iCCP", b"ICC\x00\x00x"), idat=V1_29_ICON))
        self.assertEqual(len(out), 2)
        self.assertIn("iCCP", out[0])
        self.assertIn("'iEx'", out[1])

    def test_a_command_inside_a_word_passes(self):
        for word in (b"a0Iexl", b"curly", b"xirm"):
            with self.subTest(word=word):
                self.assertEqual(self.run_on(png(idat=b"\x00" + word + b"\x00")), [])

    def test_not_a_png(self):
        self.assertIn("not a PNG", self.run_on(b"GIF89a")[0])

    def test_truncated(self):
        self.assertIn("truncated", self.run_on(png()[:-6])[0])

    def test_strip_keeps_the_pixels_and_drops_the_rest(self):
        dirty = png(chunk(b"sRGB", b"\x00"), chunk(b"caBX", b"curl"), chunk(b"iCCP", b"ICC\x00\x00x"))
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.png"
            p.write_bytes(dirty)
            self.assertEqual(main(["--strip", str(p)]), 0)
            self.assertEqual(problems(p), [])
            self.assertEqual(p.read_bytes(), png(chunk(b"sRGB", b"\x00")))

    def test_strip_reports_what_it_cannot_read(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.png"
            p.write_bytes(b"GIF89a")
            self.assertEqual(main(["--strip", str(p)]), 1)
            self.assertEqual(p.read_bytes(), b"GIF89a")


if __name__ == "__main__":
    unittest.main()
