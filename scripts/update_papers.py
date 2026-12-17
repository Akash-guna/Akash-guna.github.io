"""Add new papers from Semantic Scholar and arXiv to cv.yaml.

Usage: python scripts/update_papers.py [--cv cv.yaml] [--config papers.yaml]

Only adds papers whose normalized title is not already in the publications
section or in ignore_titles. Comments and formatting in cv.yaml are kept.
Writes a short summary of what it added to $GITHUB_STEP_SUMMARY when set.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

from ruamel.yaml import YAML
from ruamel.yaml.scalarstring import SingleQuotedScalarString

ROOT = Path(__file__).resolve().parent.parent
S2 = "https://api.semanticscholar.org/graph/v1"
ARXIV = "https://export.arxiv.org/api/query"
UA = {"User-Agent": "cv-paper-updater/1.0"}


def norm(title: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(title).lower())


def norm_name(name: str) -> str:
    return re.sub(r"[^a-z]", "", name.lower())


def get_json(url: str, retries: int = 4) -> dict:
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < retries - 1:
                time.sleep(5 * (attempt + 1))
                continue
            raise
    return {}


def s2_author_ids(cfg: dict, known: set[str]) -> list[str]:
    ids = [str(i) for i in cfg.get("semantic_scholar_author_ids") or []]
    if ids:
        return ids
    found = set()
    for name in cfg.get("name_variants") or []:
        q = urllib.parse.urlencode({"query": name, "fields": "name,papers.title", "limit": 20})
        try:
            data = get_json(f"{S2}/author/search?{q}")
        except Exception as e:  # noqa: BLE001
            print(f"Semantic Scholar search for {name!r} failed: {e}", file=sys.stderr)
            continue
        for author in data.get("data", []):
            titles = {norm(p.get("title", "")) for p in author.get("papers") or []}
            if titles & known:
                found.add(author["authorId"])
        time.sleep(1.5)
    print(f"Semantic Scholar author IDs matched by known titles: {sorted(found)}")
    return sorted(found)


def s2_papers(author_id: str) -> list[dict]:
    fields = "title,year,venue,journal,authors,externalIds,publicationDate,url"
    data = get_json(f"{S2}/author/{author_id}/papers?fields={fields}&limit=100")
    out = []
    for p in data.get("data", []):
        ext = p.get("externalIds") or {}
        venue = p.get("venue") or (p.get("journal") or {}).get("name") or ""
        if not venue and ext.get("ArXiv"):
            venue = f"arXiv:{ext['ArXiv']}"
        out.append(
            {
                "title": p.get("title") or "",
                "authors": [a.get("name", "") for a in p.get("authors") or []],
                "venue": venue,
                "date": p.get("publicationDate") or (str(p["year"]) if p.get("year") else None),
                "doi": ext.get("DOI"),
                "url": None if ext.get("DOI") else (f"https://arxiv.org/abs/{ext['ArXiv']}" if ext.get("ArXiv") else p.get("url")),
            }
        )
    return out


def arxiv_papers(cfg: dict) -> list[dict]:
    variants = {norm_name(n) for n in cfg.get("name_variants") or []}
    ns = {"a": "http://www.w3.org/2005/Atom"}
    out = []
    q = " OR ".join(f'au:"{n}"' for n in ["Akash Guna"] + list(cfg.get("arxiv_queries") or []))
    url = f"{ARXIV}?{urllib.parse.urlencode({'search_query': q, 'max_results': 50})}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
            root = ET.fromstring(r.read())
    except Exception as e:  # noqa: BLE001
        print(f"arXiv query failed: {e}", file=sys.stderr)
        return out
    for entry in root.findall("a:entry", ns):
        authors = [a.findtext("a:name", "", ns) for a in entry.findall("a:author", ns)]
        if not any(norm_name(a) in variants for a in authors):
            continue
        arxiv_id = entry.findtext("a:id", "", ns).rsplit("/abs/", 1)[-1]
        out.append(
            {
                "title": " ".join(entry.findtext("a:title", "", ns).split()),
                "authors": authors,
                "venue": f"arXiv:{re.sub(r'v[0-9]+$', '', arxiv_id)}",
                "date": entry.findtext("a:published", "", ns)[:10] or None,
                "doi": None,
                "url": f"https://arxiv.org/abs/{re.sub(r'v[0-9]+$', '', arxiv_id)}",
            }
        )
    return out


def to_entry(p: dict, cfg: dict) -> dict:
    variants = {norm_name(n) for n in cfg.get("name_variants") or []}
    me = cfg.get("display_name") or "*Me*"
    authors = [SingleQuotedScalarString(me) if norm_name(a) in variants else a for a in p["authors"]]
    entry = {"title": SingleQuotedScalarString(p["title"]), "authors": authors}
    if p.get("doi"):
        entry["doi"] = p["doi"]
    elif p.get("url"):
        entry["url"] = p["url"]
    if p.get("venue"):
        entry["journal"] = p["venue"]
    if p.get("date"):
        entry["date"] = SingleQuotedScalarString(str(p["date"])[:7])
    return entry


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cv", default=str(ROOT / "cv.yaml"))
    ap.add_argument("--config", default=str(ROOT / "papers.yaml"))
    args = ap.parse_args()

    yaml = YAML()
    yaml.preserve_quotes = True
    yaml.width = 4096
    yaml.indent(mapping=2, sequence=4, offset=2)
    cv_path = Path(args.cv)
    doc = yaml.load(cv_path.read_text(encoding="utf-8"))
    cfg = YAML(typ="safe").load(Path(args.config).read_text(encoding="utf-8")) or {}

    pubs = doc["cv"]["sections"].setdefault("publications", [])
    known = {norm(p["title"]) for p in pubs}
    skip = known | {norm(t) for t in cfg.get("ignore_titles") or []}

    candidates: list[dict] = []
    for aid in s2_author_ids(cfg, known):
        try:
            candidates += s2_papers(aid)
        except Exception as e:  # noqa: BLE001
            print(f"Semantic Scholar papers for {aid} failed: {e}", file=sys.stderr)
        time.sleep(1.5)
    candidates += arxiv_papers(cfg)

    added = []
    for p in sorted(candidates, key=lambda p: str(p.get("date") or ""), reverse=True):
        key = norm(p["title"])
        if not key or key in skip:
            continue
        skip.add(key)
        pubs.insert(0, to_entry(p, cfg))
        added.append(p)

    if not added:
        print("No new papers.")
        return 0

    with cv_path.open("w", encoding="utf-8") as f:
        yaml.dump(doc, f)
    lines = [f"- {p['title']} ({p.get('venue') or 'venue unknown'}, {p.get('date') or 'date unknown'})" for p in added]
    print("Added:\n" + "\n".join(lines))
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write("### New papers added to cv.yaml\n" + "\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
