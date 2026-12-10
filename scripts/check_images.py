"""
The plugin folder's PNGs carry pixels and nothing else.

Anthropic's directory screens the printable text in every image for commands
and credentials. v1.28.0 was refused because assets/logo.png carried a C2PA
provenance chunk (caBX) from the image generator, whose CBOR holds "curl" and
"$self#jumbf=…": a download command and an environment variable, to a text
screen. Any text-bearing chunk can do the same, so only the chunks that
describe the image are allowed. Design tools add others (iCCP, tEXt, eXIf);
--strip drops them in place and leaves the pixel data byte for byte.

The pixels are screened too. v1.29.0's icon carried no metadata at all, yet was
flagged for a download command: its compressed image data happened to spell
"iEx", "iRM" and "iWr" between non-letters, which a text screen reads as
PowerShell's iex, irm and iwr. No strip fixes that; re-encode or downscale the
image until the bytes no longer spell one.

Usage: check_images.py [--strip] PATH...   (exit 1 and one line per offending file)
"""

from __future__ import annotations

import re
import struct
import sys
from pathlib import Path

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"

# The critical chunks, plus colour and density hints that hold only numbers.
ALLOWED = {
    b"IHDR", b"PLTE", b"tRNS", b"IDAT", b"IEND",
    b"sRGB", b"gAMA", b"cHRM", b"sBIT", b"bKGD", b"pHYs",
}

# Words that fetch or run code (curl, wget and PowerShell's), as whole words in
# any case anywhere in the file: the directory reads an image's bytes as text,
# not its chunks.
COMMAND = re.compile(
    rb"(?<![A-Za-z])(curl|wget|irm|iwr|iex|invoke-restmethod|invoke-webrequest|invoke-expression)(?![A-Za-z])",
    re.IGNORECASE,
)


def chunks(data: bytes) -> list[tuple[bytes, bytes]]:
    """(type, whole chunk) in file order; raises ValueError on a malformed PNG."""
    if data[:8] != PNG_MAGIC:
        raise ValueError("not a PNG")
    out, i = [], 8
    while i < len(data):
        if i + 8 > len(data):
            raise ValueError("truncated chunk header")
        (n,) = struct.unpack(">I", data[i : i + 4])
        out.append((data[i + 4 : i + 8], data[i : i + 12 + n]))
        i += 12 + n
    if i != len(data):
        raise ValueError("truncated chunk")
    return out


def problems(path: Path) -> list[str]:
    data = path.read_bytes()
    try:
        kinds = [k for k, _ in chunks(data)]
    except ValueError as e:
        return [f"{path}: {e}"]
    out = []
    extra = sorted({k.decode("latin-1") for k in kinds if k not in ALLOWED})
    if extra:
        out.append(f"{path}: carries {', '.join(extra)}; strip everything but the image chunks (--strip)")
    words = [f"{m.group().decode('latin-1')!r} at byte {m.start()}" for m in COMMAND.finditer(data)]
    if words:
        out.append(f"{path}: its bytes spell {', '.join(words)}; re-encode or downscale it")
    return out


def strip(path: Path) -> None:
    """Rewrite path with only the allowed chunks; raises ValueError if it is no PNG."""
    data = path.read_bytes()
    kept = b"".join(c for k, c in chunks(data) if k in ALLOWED)
    path.write_bytes(PNG_MAGIC + kept)


def main(argv: list[str]) -> int:
    if argv[:1] == ["--strip"]:
        argv = argv[1:]
        for a in argv:
            try:
                strip(Path(a))
            except ValueError as e:
                print(f"{a}: {e}", file=sys.stderr)
    found = [p for a in argv for p in problems(Path(a))]
    for line in found:
        print(line, file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
