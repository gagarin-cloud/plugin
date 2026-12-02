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

from check_images import problems

ROOT = Path(__file__).resolve().parent.parent / "plugin"


def chunk(kind: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def png(*extra: bytes) -> bytes:
    """A 1x1 black PNG with the given chunks between IHDR and IDAT."""
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0))
        + b"".join(extra)
        + chunk(b"IDAT", zlib.compress(b"\x00\x00"))
        + chunk(b"IEND", b"")
    )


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

    def test_not_a_png(self):
        self.assertIn("not a PNG", self.run_on(b"GIF89a")[0])

    def test_truncated(self):
        self.assertIn("truncated", self.run_on(png()[:-6])[0])

    def test_the_plugin_folder_is_clean(self):
        pngs = sorted(ROOT.rglob("*.png"))
        self.assertTrue(pngs)
        for p in pngs:
            with self.subTest(png=str(p.relative_to(ROOT))):
                self.assertEqual(problems(p), [])


if __name__ == "__main__":
    unittest.main()
