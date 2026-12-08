#!/usr/bin/env python3
"""Pull text out of a PDF and print the passages around given keywords.

Standard library only (no pdftotext / pypdf needed): it inflates the PDF's
compressed content streams and reads the text-showing operators. Good enough for
prospectuses and final terms produced by word processors; it will miss text in
scanned images and may garble fonts with custom encodings.

Usage:
    python3 pdf_text.py FILE.pdf "Base Prospectus dated" "minimum denomination" ...
    python3 pdf_text.py FILE.pdf --dump > out.txt      # whole text

Each keyword is a case-insensitive regular expression; up to 3 hits are shown,
with about 250 characters either side.

Typical checks:
    final terms  -> "Base Prospectus dated" "supplement" "<ISIN>"
    base / IM    -> "minimum denomination" "Switzerland" "SIX" "admitted to trading"
"""
import re
import sys
import zlib


def streams(data: bytes):
    for m in re.finditer(rb"stream\r?\n", data):
        start = m.end()
        end = data.find(b"endstream", start)
        if end < 0:
            continue
        chunk = data[start:end]
        try:
            yield zlib.decompress(chunk)
        except Exception:
            try:
                yield zlib.decompressobj().decompress(chunk)
            except Exception:
                pass


ESC = {b"n": b"\n", b"r": b"", b"t": b" ", b"b": b"", b"f": b""}


def text_of(content: bytes) -> str:
    out = []
    for block in re.findall(rb"BT(.*?)ET", content, re.S):
        parts = []
        for s in re.findall(rb"\(((?:\\.|[^\\)])*)\)", block):
            s = re.sub(rb"\\([nrtbf()\\])", lambda m: ESC.get(m.group(1), m.group(1)), s)
            s = re.sub(rb"\\([0-7]{1,3})", lambda m: bytes([int(m.group(1), 8) & 255]), s)
            parts.append(s)
        out.append(b"".join(parts))
    return b" ".join(out).decode("latin-1")


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    data = open(argv[1], "rb").read()
    full = " ".join(t for t in (text_of(c) for c in streams(data)) if t.strip())
    full = re.sub(r"\s+", " ", full)
    if "--dump" in argv[2:]:
        print(full)
        return 0
    print(f"[{len(full)} characters of text extracted]")
    if len(full) < 500:
        print("Very little text: the PDF may be scanned or use custom font encodings.")
    for kw in argv[2:]:
        hits = list(re.finditer(kw, full, re.I))[:3]
        if not hits:
            print(f"[{kw}] not found")
        for m in hits:
            print(f"[{kw}] ...{full[max(0, m.start() - 250):m.end() + 250]}...")
            print("--")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
