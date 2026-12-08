#!/usr/bin/env python3
"""Validate ISIN / CUSIP check digits for one or many identifiers.

Usage:
    python3 validate_ids.py BE0002922038 037833100 ...
    echo "BE0002922038\nBE0390282516" | python3 validate_ids.py -

Prints one line per identifier: <id>\t<ISIN|CUSIP|?>\t<OK|INVALID>
Exit code 0 if every identifier is valid, 1 otherwise.
"""
import sys


def isin_ok(s: str) -> bool:
    s = s.strip().upper()
    if (len(s) != 12 or not s.isascii() or not s[:2].isalpha()
            or not s[2:11].isalnum() or not s[-1].isdigit()):
        return False
    digits = "".join(str(int(c, 36)) for c in s[:11])
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch) * (2 if i % 2 == 0 else 1)
        total += n // 10 + n % 10
    return (10 - total % 10) % 10 == int(s[-1])


def cusip_ok(s: str) -> bool:
    s = s.strip().upper()
    if len(s) != 9 or not s.isascii() or not s[-1].isdigit():
        return False
    special = {"*": 36, "@": 37, "#": 38}
    total = 0
    for i, c in enumerate(s[:8]):
        if c.isalnum():
            v = int(c, 36)
        elif c in special:
            v = special[c]
        else:
            return False
        if i % 2 == 1:
            v *= 2
        total += v // 10 + v % 10
    return (10 - total % 10) % 10 == int(s[-1])


def main(argv):
    ids = argv[1:]
    if ids == ["-"] or not ids:
        ids = sys.stdin.read().split()
    all_ok = True
    for raw in ids:
        s = raw.strip().upper()
        if len(s) == 12:
            kind, ok = "ISIN", isin_ok(s)
        elif len(s) == 9:
            kind, ok = "CUSIP", cusip_ok(s)
        else:
            kind, ok = "?", False
        all_ok &= ok
        print(f"{s}\t{kind}\t{'OK' if ok else 'INVALID'}")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
