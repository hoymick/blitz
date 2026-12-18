"""Assemble blitz/static/favicon.ico (16/32/48) from the PNGs written by scripts/brand_assets.js.
ICO files may hold PNG payloads directly, so no imaging library is needed."""
import struct
from pathlib import Path

S = Path(__file__).resolve().parent.parent / "blitz" / "static"
pngs = [(n, (S / f"icon-{n}.png").read_bytes()) for n in (16, 32, 48)]
header = struct.pack("<HHH", 0, 1, len(pngs))
offset = 6 + 16 * len(pngs)
entries, data = b"", b""
for n, png in pngs:
    entries += struct.pack("<BBBBHHII", n, n, 0, 0, 1, 32, len(png), offset + len(data))
    data += png
(S / "favicon.ico").write_bytes(header + entries + data)
for n, _ in pngs:
    (S / f"icon-{n}.png").unlink()
print("favicon.ico", len(header + entries + data), "bytes")
