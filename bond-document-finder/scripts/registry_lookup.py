#!/usr/bin/env python3
"""Look ISINs up in the document registry: what earlier runs already found.

Usage:
    python3 registry_lookup.py ISIN1 ISIN2 ...
    python3 registry_lookup.py - < isins.txt
    python3 registry_lookup.py --workdir <dir>     ISINs from <dir>/isins.txt; issuer and issue date from
                                                   its firds.json / figi.json; writes <dir>/manual_registry.json
                                                   (known bonds as fixed bases, for base_picker.py)

One line per ISIN:
    KNOWN   bond solved before: its base, supplements and status. Confirmed statuses need no new search.
    ISSUER  bond is new but its issuer is on file: the base versions on file and a date-rule candidate
            (still to confirm with check 1 or 2), plus a warning when the file may be out of date.
    NEW     nothing on file: research as usual.

The registry is one JSON file per issuer (<LEI>.json, or name-<slug>.json without an LEI) in two folders:
    shared  <skill>/registry/          ships with the skill; only document-confirmed entries
    local   ~/.bond-finder/registry/   this user's runs (BOND_REGISTRY_LOCAL overrides); laid over shared
Never read those files directly: this script prints only the lines for the ISINs asked about.
"""
import datetime
import json
import os
import re
import sys
from pathlib import Path

SHARED = Path(__file__).resolve().parent.parent / "registry"
LOCAL = Path(os.environ.get("BOND_REGISTRY_LOCAL", "~/.bond-finder/registry")).expanduser()

RANK = ["Named in final terms", "Named in a sibling's final terms (same programme)",
        "Standalone (not under programme)", "By date, programme fits", "By date only (unconfirmed)",
        "By date, version list incomplete", "Earlier base", "Later base (not in force at issue)",
        "Pattern URL (unverified)", "Gated", "Link failed (not retrieved)"]
CONFIRMED = RANK[:4]
NO_BASE = "No base document found"
BY_DESIGN = re.compile(r"^(No prospectus|144A|Private placement|Exempt)", re.I)


def rank(status):
    """Position of a status in RANK (prefix match, so ', issue date estimated' suffixes count); no-base last."""
    for n, r in enumerate(RANK):
        if (status or "").startswith(r):
            return n
    return len(RANK)


def norm_name(s):
    return re.sub(r"[\W_]", "", (s or "").upper())  # \W keeps CJK letters, so non-Latin names stay distinct


def merge(dst, src):
    """Lay issuer entry src over dst: documents by URL, bonds by ISIN, the better status wins (ties: src)."""
    dst.setdefault("names", [])
    dst["names"] = sorted(set(dst["names"]) | set(src.get("names", [])))
    for k in ("issuer", "lei"):
        dst[k] = dst.get(k) or src.get(k, "")  # first value wins: a later run must not rename an issuer
    docs = {d["url"]: d for d in dst.get("documents", [])}
    for d in src.get("documents", []):
        old = docs.get(d["url"])
        if old:
            d = dict(d, isins=sorted(set(old.get("isins", [])) | set(d.get("isins", []))))
            if rank(old.get("status")) < rank(d.get("status")):
                d["status"] = old["status"]
        docs[d["url"]] = d
    dst["documents"] = sorted(docs.values(), key=lambda d: (d.get("date") or "", d["url"]))
    bonds = dst.setdefault("bonds", {})
    for i, b in src.get("bonds", {}).items():
        if i not in bonds or rank(b.get("status")) <= rank(bonds[i].get("status")):
            bonds[i] = b
    dst["updated"] = max(dst.get("updated", ""), src.get("updated", ""))
    return dst


def load(dirs=(SHARED, LOCAL)):
    """Issuer key (file stem) -> merged entry. shortcut: reads every file each run, fine to ~10k issuers;
    add an ISIN/LEI index file if that gets slow."""
    reg = {}
    for d in dirs:
        for f in sorted(Path(d).glob("*.json")) if Path(d).is_dir() else []:
            reg[f.stem] = merge(reg.get(f.stem, {}), json.loads(f.read_text()))
    return reg


def index(reg):
    by_isin, by_lei, by_name = {}, {}, {}
    for k, e in reg.items():
        for i in e.get("bonds", {}):
            by_isin[i] = k
        if e.get("lei"):
            by_lei[e["lei"]] = k
        for n in e.get("names", []) + [e.get("issuer", "")]:
            if norm_name(n):
                by_name[norm_name(n)] = k
    return by_isin, by_lei, by_name


def workdir_info(w):
    """ISIN -> {lei, names, issue_date, issue_src} from a run's firds.json / figi.json / rows.json."""
    info = {}

    def get(i):
        return info.setdefault(i, {"lei": "", "names": [], "issue_date": "", "issue_src": ""})
    p = Path(w or "")
    if w and (p / "firds.json").exists():
        for i, f in json.loads((p / "firds.json").read_text()).items():
            if f.get("status", "OK") == "OK":
                e = get(i)
                e["lei"] = f.get("lei", "")
                e["names"] += [f.get("issuer", "")]
                e["issue_date"], e["issue_src"] = f.get("issue_date", ""), "FIRDS: " + f.get("date_source", "")
    if w and (p / "figi.json").exists():
        for i, g in json.loads((p / "figi.json").read_text()).items():
            if g and g[0]:
                get(i)["names"] += [g[0]]
    if w and (p / "rows.json").exists():
        r = json.loads((p / "rows.json").read_text())
        for i, n in r.get("issuer", {}).items():
            get(i)["names"] += [n]
        for i, s in r.get("status", {}).items():
            if s.get("issue"):
                e = get(i)
                e["issue_date"], e["issue_src"] = s["issue"], s.get("issue_src", "")
    for e in info.values():
        e["names"] = sorted({n for n in e["names"] if n})
    return info


def find_issuer(inf, idx, reg):
    _, by_lei, by_name = idx
    if inf.get("lei") in by_lei:
        return by_lei[inf["lei"]]
    for n in inf.get("names", []):
        k = by_name.get(norm_name(n))
        if k and not (inf.get("lei") and reg[k].get("lei") and reg[k]["lei"] != inf["lei"]):
            return k
    return None


def docs_of(e, urls):
    d = {x["url"]: x for x in e.get("documents", [])}
    return [d[u] for u in urls if u in d]


def describe(isin, reg, idx, inf):
    """(kind, line) for one ISIN."""
    k = idx[0].get(isin)
    if k:
        e, b = reg[k], reg[k]["bonds"][isin]
        head = f"{isin}  KNOWN   {e.get('issuer', k)}"
        if b.get("status") == NO_BASE:
            return "KNOWN", f"{head} | no base: {b.get('reason', '')} (run {b.get('run', '?')})"
        bases = ", ".join(f"{d.get('date', '?')} {d.get('type', '')}" for d in docs_of(e, b.get("bases", [])))
        tail = "" if b.get("status") in CONFIRMED else " | unconfirmed: run check 1 or 2"
        return "KNOWN", (f"{head} | base {bases} (+{len(b.get('supps', []))} suppl., "
                         f"{len(b.get('issue_docs', []))} issue doc) | {b.get('status')} | issue {b.get('issue_date', '?')}{tail}")
    k = find_issuer(inf, idx, reg)
    if not k:
        return "NEW", f"{isin}  NEW"
    e = reg[k]
    bases = sorted({(d.get("date", ""), d.get("type", "")) for d in e.get("documents", [])
                    if d.get("kind") in ("base", "register") and d.get("date")})
    on_file = ", ".join(f"{d} {t}" for d, t in bases[-6:]) or "none"
    line = f"{isin}  ISSUER  {e.get('issuer', k)} | {len(e.get('bonds', {}))} bonds on file | bases: {on_file}"
    issue = inf.get("issue_date", "")
    if len({t for _, t in bases}) > 1:
        line += " | several document types: confirm the programme"
    if issue and bases:
        cand = [b for b in bases if b[0] <= issue]
        line += f" | candidate for issue {issue}: {cand[-1][0]} (by date, confirm)" if cand else f" | no base on file before issue {issue}"
        if cand and (datetime.date.fromisoformat(issue[:10]) - datetime.date.fromisoformat(cand[-1][0][:10])).days > 365:
            line += " | candidate is over 12 months older than the issue (EU bases expire): look for a newer version"
        elif issue > e.get("updated", ""):
            line += f" | file last updated {e.get('updated', '?')}: look for newer versions and supplements"
    return "ISSUER", line


def manual_entry(reg, isins):
    """Known bonds in work-folder format (references/workdir-format.md) for base_picker.py."""
    out = {"issuer": "registry", "source": "registry_lookup.py", "isins": [], "bases": [], "ft": [],
           "issue_dates": {}, "none": []}
    idx = index(reg)
    for i in isins:
        k = idx[0].get(i)
        if not k:
            continue
        e, b = reg[k], reg[k]["bonds"][i]
        if b.get("status") == NO_BASE:
            if BY_DESIGN.match(b.get("reason", "")):  # only facts that don't go stale
                out["none"].append([i, b["reason"], "", "from registry"])
                out["isins"].append(i)
            continue
        bases = docs_of(e, b.get("bases", []))
        if not bases:
            continue
        out["isins"].append(i)
        if b.get("issue_date"):
            out["issue_dates"][i] = b["issue_date"]
        supps = [[d.get("date", ""), d["url"], d.get("type", "Supplement")] for d in docs_of(e, b.get("supps", []))]
        for d in bases:
            out["bases"].append({"isins": [i], "date": d.get("date", ""), "name": f"{d.get('type', 'Base')} {d.get('date', '')}",
                                 "url": d["url"], "status": b["status"], "type": d.get("type", "Base prospectus"),
                                 "note": f"from registry (run {b.get('run', '?')})", "supps": supps})
        for d in docs_of(e, b.get("issue_docs", [])):
            out["ft"].append([i, d.get("date", ""), d.get("type", ""), d["url"], d.get("status", ""), d.get("type", "")])
    return out


def main(argv):
    w = argv[argv.index("--workdir") + 1] if "--workdir" in argv else None
    args = [a for a in argv[1:] if a not in ("--workdir", w)]
    if args == ["-"]:
        args = sys.stdin.read().split()
    if not args and w:
        args = Path(w, "isins.txt").read_text().split()
    isins = [a.strip().upper() for a in args if a.strip()]
    reg = load()
    idx = index(reg)
    info = workdir_info(w)
    count = {}
    for i in isins:
        kind, line = describe(i, reg, idx, info.get(i, {}))
        count[kind] = count.get(kind, 0) + 1
        print(line)
    print(f"\n{len(isins)} ISINs: " + ", ".join(f"{n} {k}" for k, n in sorted(count.items())) +
          f" ({len(reg)} issuers on file)")
    if w:
        m = manual_entry(reg, isins)
        Path(w, "manual_registry.json").write_text(json.dumps(m, indent=1))
        print(f"wrote {Path(w, 'manual_registry.json')}: {len(m['isins'])} known bonds for base_picker.py")


if __name__ == "__main__":
    main(sys.argv)
