"""
The plugin folder's PNGs carry pixels and nothing else.

Anthropic's directory screens the printable text in every image for commands
and credentials. v1.28.0 was refused because assets/logo.png carried a C2PA
provenance chunk (caBX) from the image generator, whose CBOR holds "curl" and
"$self#jumbf=…": a download command and an environment variable, to a text
screen. Any text-bearing chunk can do the same, so only the chunks that
describe the image are allowed; strip the rest before committing.

Usage: check_images.py PATH...   (exit 1 and one line per offending file)
"""

from __future__ import annotations

import struct
import sys
from pathlib import Path

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"

# The critical chunks, plus colour and density hints that hold no text.
ALLOWED = {b"IHDR", b"PLTE", b"tRNS", b"IDAT", b"IEND", b"sRGB", b"gAMA", b"pHYs"}


def chunks(data: bytes) -> list[str]:
    """Chunk types in file order; raises ValueError on a malformed PNG."""
    if data[:8] != PNG_MAGIC:
        raise ValueError("not a PNG")
    out, i = [], 8
    while i < len(data):
        if i + 8 > len(data):
            raise ValueError("truncated chunk header")
        (n,) = struct.unpack(">I", data[i : i + 4])
        out.append(data[i + 4 : i + 8].decode("latin-1"))
        i += 12 + n
    if i != len(data):
        raise ValueError("truncated chunk")
    return out


def problems(path: Path) -> list[str]:
    try:
        kinds = chunks(path.read_bytes())
    except ValueError as e:
        return [f"{path}: {e}"]
    extra = sorted({k for k in kinds if k.encode("latin-1") not in ALLOWED})
    if extra:
        return [f"{path}: carries {', '.join(extra)}; strip everything but the image chunks"]
    return []


def main(argv: list[str]) -> int:
    found = [p for a in argv for p in problems(Path(a))]
    for line in found:
        print(line, file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
