#!/usr/bin/env python3
"""Keep state pages short without losing a word. Python stdlib only, no keys, no network.

A state page is a card at the top (title + bold Status now / Open / Next step / Decided / Key files lines)
and then one dated entry per update: a line `## YYYY-MM-DD short label` and what was done under it.
When a page passes LIMIT bytes, its oldest entries move word for word to
brain/10-Office/archive/state/<page>.md. A full copy of the old page goes to
brain/10-Office/archive/backups/YYYY-MM-DD/ first. Nothing is deleted.

Before you trim, rewrite the card so every open item, decision and next step of the entries you move is in it.

  python3 tools/state_trim.py scan                      every state page and its size
  python3 tools/state_trim.py plan <page>               the entries, what to move, the page's sha256
  python3 tools/state_trim.py apply <page> --move 1-4 --expect-sha <sha>

apply writes only when every check passes: the page did not change since plan, every non-blank line of the old
page is on the new page or in the archive, and the new page is smaller. Otherwise nothing changes.
"""
import argparse
import datetime
import hashlib
import os
import re
import sys
from pathlib import Path

LIMIT = 8000          # bytes per state page (same measure as `wc -c`)
KEEP_NEWEST = 2       # plan never suggests moving the newest entries
ROOT = Path(__file__).resolve().parents[1]
OFFICE = Path(os.environ.get("STATE_TRIM_OFFICE") or ROOT / "brain" / "10-Office").resolve()
# Old-style card sections (from the first template). Never moved: they are the card.
CARD_HEADING = re.compile(r"^## (status|decided|open|next step|key files)", re.I)


class Refused(Exception):
    pass


def split(text):
    """(head, [(heading, body), ...]): head is everything before the first movable `## ` entry."""
    lines = text.splitlines(keepends=True)
    head, entries, fence = [], [], False
    for line in lines:
        if line.lstrip().startswith("```"):
            fence = not fence
        if not fence and line.startswith("## ") and not CARD_HEADING.match(line):
            entries.append([line, ""])
        elif entries and not (not fence and CARD_HEADING.match(line)):
            entries[-1][1] += line
        else:
            if entries and CARD_HEADING.match(line):
                raise Refused(f"card section {line.strip()!r} sits below a dated entry: move it up into the card first")
            head.append(line)
    return "".join(head), [(h, b) for h, b in entries]


def pages():
    return sorted(p for p in (OFFICE / "state").glob("*.md") if p.name != "INDEX.md")


def numbers(spec, count):
    out = set()
    for part in filter(None, (spec or "").split(",")):
        a, _, b = part.partition("-")
        out.update(range(int(a), int(b or a) + 1))
    if not out or min(out) < 1 or max(out) > count:
        raise Refused(f"--move must name entries 1-{count}")
    return out


def cmd_scan():
    for p in pages():
        size = p.stat().st_size
        print(f"{'OVER' if size > LIMIT else 'ok':5} {size:7} / {LIMIT}  {p.relative_to(OFFICE)}")


def cmd_plan(page):
    text = page.read_bytes().decode("utf-8")
    head, entries = split(text)
    print(f"{page.name}: {len(text.encode())} bytes, limit {LIMIT}")
    print(f"sha256 {hashlib.sha256(text.encode()).hexdigest()}")
    print(f"card {len(head.encode())} bytes")
    size, suggest = len(text.encode()), []
    for n, (h, b) in enumerate(entries, 1):
        nbytes = len((h + b).encode())
        if size > LIMIT - 1000 and n <= len(entries) - KEEP_NEWEST:
            suggest.append(n)
            size -= nbytes
        print(f"{n:5} {'move' if n in suggest else 'keep':5} {nbytes:6}  {h.strip()}")
    if not entries:
        print("No `## YYYY-MM-DD` entries: add a dated heading above each update first (change no other line).")
    elif suggest:
        print(f"Suggested: --move {','.join(map(str, suggest))}. Rewrite the card first.")


def cmd_apply(page, move, expect_sha, today=None):
    text = page.read_bytes().decode("utf-8")
    if expect_sha and hashlib.sha256(text.encode()).hexdigest() != expect_sha:
        raise Refused("page changed since plan: read it again")
    head, entries = split(text)
    chosen = numbers(move, len(entries))
    kept = [h + b for n, (h, b) in enumerate(entries, 1) if n not in chosen]
    moved = "".join(h + b for n, (h, b) in enumerate(entries, 1) if n in chosen)
    today = today or datetime.date.today().isoformat()
    archive = OFFICE / "archive" / "state" / page.name
    old_archive = archive.read_bytes().decode("utf-8") if archive.exists() else f"# {page.stem}: older entries\n\nMoved word for word by tools/state_trim.py.\n"
    new_archive = old_archive.rstrip("\r\n") + f"\n\n<!-- moved {today} -->\n" + moved
    head = head.rstrip("\r\n") + "\n\n"
    if "archive/state/" not in head:
        head += f"Older entries, word for word: `10-Office/archive/state/{page.name}`.\n\n"
    new_page = head + "".join(kept)
    have = set(new_page.splitlines()) | set(new_archive.splitlines())
    lost = [l for l in text.splitlines() if l.strip() and l not in have]
    if lost:
        raise Refused(f"{len(lost)} lines would be lost, first: {lost[0][:80]!r}")
    if len(new_page.encode()) >= len(text.encode()):
        raise Refused("the new page is not smaller")
    backup = OFFICE / "archive" / "backups" / today / f"state__{page.name}.bak"
    backup.parent.mkdir(parents=True, exist_ok=True)
    if not backup.exists():
        backup.write_bytes(text.encode("utf-8"))
    archive.parent.mkdir(parents=True, exist_ok=True)
    archive.write_bytes(new_archive.encode("utf-8"))
    page.write_bytes(new_page.encode("utf-8"))
    print(f"{page.name}: {len(text.encode())} to {len(new_page.encode())} bytes; {len(chosen)} entries moved to {archive.relative_to(OFFICE)}")
    if len(new_page.encode()) > LIMIT:
        print(f"Still over {LIMIT}: shorten the card or move more entries.")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Keep state pages short without losing a word.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("scan")
    for name in ("plan", "apply"):
        s = sub.add_parser(name)
        s.add_argument("page")
        if name == "apply":
            s.add_argument("--move", required=True, help="entry numbers from plan, e.g. 1-4,6")
            s.add_argument("--expect-sha", help="the sha256 plan printed")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "scan":
            return cmd_scan()
        page = Path(a.page)
        if not page.is_file():
            page = OFFICE / "state" / Path(a.page).name
        if not page.resolve().is_relative_to(OFFICE / "state") or page.name == "INDEX.md":
            raise Refused("only pages in brain/10-Office/state/ (not INDEX.md)")
        cmd_plan(page) if a.cmd == "plan" else cmd_apply(page, a.move, a.expect_sha)
    except Refused as e:
        print(f"REFUSED: {e}. Nothing changed.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
