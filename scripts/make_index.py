#!/usr/bin/env python3
"""Write the _index.json metadata sidecar for a folder of new documents (demo / any new batch).

    python scripts/make_index.py DIR --source "TA demo batch" --version 2026-11

The completeness check needs source, title and date/version. Markdown front matter can supply
them; PDF, HTML and TXT files cannot, so this records what the operator states. The title is the
file name unless given with --title FILE=TITLE. Existing entries and front matter are kept.
It does not touch the verification checks. Use --skip FILE to leave a file without metadata
(for example to show that the completeness check quarantines it).
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

SUPPORTED = {".pdf", ".html", ".htm", ".md", ".txt"}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dir", type=Path)
    ap.add_argument("--source", required=True, help="where the documents came from")
    ap.add_argument("--version", required=True, help="document date or version, e.g. 2026-11")
    ap.add_argument("--title", action="append", default=[], metavar="FILE=TITLE")
    ap.add_argument("--skip", action="append", default=[], metavar="FILE")
    a = ap.parse_args()
    if not a.dir.is_dir():
        ap.error(f"not a folder: {a.dir}")
    titles = dict(t.split("=", 1) for t in a.title)
    idx = a.dir / "_index.json"
    entries = {e["file"]: e for e in json.loads(idx.read_text(encoding="utf-8"))} if idx.exists() else {}
    for p in sorted(a.dir.iterdir()):
        if p.suffix.lower() not in SUPPORTED or p.name.startswith("_") or p.name in a.skip:
            continue
        if p.suffix.lower() == ".md" and p.read_text(encoding="utf-8", errors="replace").startswith("---"):
            continue
        if p.name not in entries:
            slug = re.sub(r"[^a-z0-9]+", "-", p.stem.lower()).strip("-")
            entries[p.name] = {"file": p.name, "doc_id": slug,
                               "title": titles.get(p.name, p.stem.replace("-", " ").replace("_", " ")),
                               "doc_version": a.version, "source": a.source}
        print("indexed metadata for", p.name)
    idx.write_text(json.dumps(list(entries.values()), indent=2) + "\n", encoding="utf-8")
    print("wrote", idx)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
