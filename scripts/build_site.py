"""Build the static website from cv.yaml.

Usage: python scripts/build_site.py [--cv cv.yaml] [--out _site] [--pdf path/to/resume.pdf]

Reads the same RenderCV file that produces the resume PDF, renders
site/index.html.j2 into <out>/index.html, and copies the stylesheet,
the resume PDF and the legacy/ folder next to it.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import re
import shutil
from pathlib import Path

import jinja2
import yaml
from markupsafe import Markup

ROOT = Path(__file__).resolve().parent.parent

MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()

SOCIAL_URLS = {
    "LinkedIn": "https://www.linkedin.com/in/{}",
    "GitHub": "https://github.com/{}",
    "X": "https://x.com/{}",
    "Google Scholar": "https://scholar.google.com/citations?user={}",
    "ORCID": "https://orcid.org/{}",
    "ResearchGate": "https://www.researchgate.net/profile/{}",
    "YouTube": "https://www.youtube.com/@{}",
}


def md_inline(text: object) -> str:
    """Render the small Markdown subset RenderCV uses: links, bold, italic."""
    if text is None:
        return ""
    s = html.escape(str(text), quote=False)
    s = re.sub(
        r"\[([^\]]+)\]\(([^)\s]+)\)",
        lambda m: f'<a href="{html.escape(html.unescape(m.group(2)))}">{m.group(1)}</a>',
        s,
    )
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![\w*])\*([^*]+)\*(?![\w*])", r"<em>\1</em>", s)
    return s


def fmt_date(value: object) -> str:
    if value is None or value == "":
        return ""
    if isinstance(value, (dt.date, dt.datetime)):
        return f"{MONTHS[value.month - 1]} {value.year}"
    s = str(value)
    if s.lower() == "present":
        return "Present"
    m = re.fullmatch(r"(\d{4})-(\d{2})(?:-\d{2})?", s)
    if m:
        return f"{MONTHS[int(m.group(2)) - 1]} {m.group(1)}"
    return s


def date_range(entry: dict) -> str:
    if entry.get("date"):
        return fmt_date(entry["date"])
    start, end = fmt_date(entry.get("start_date")), fmt_date(entry.get("end_date"))
    if start and end:
        return f"{start} – {end}"
    return start or end


def pub_link(entry: dict) -> str:
    if entry.get("url"):
        return str(entry["url"])
    if entry.get("doi"):
        return f"https://doi.org/{entry['doi']}"
    return ""


def social_links(cv: dict) -> list[dict]:
    links = []
    for item in cv.get("social_networks") or []:
        pattern = SOCIAL_URLS.get(item.get("network"))
        if pattern:
            links.append({"label": item["network"], "url": pattern.format(item["username"])})
    return links


def build(cv_path: Path, out: Path, pdf: Path | None) -> None:
    data = yaml.safe_load(cv_path.read_text(encoding="utf-8"))
    cv = data["cv"]
    sections = cv.get("sections") or {}

    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader(ROOT / "site"),
        autoescape=jinja2.select_autoescape(["html", "j2"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["md"] = lambda t: Markup(md_inline(t))
    env.globals.update(date_range=date_range, pub_link=pub_link, fmt_date=fmt_date)

    html_out = env.get_template("index.html.j2").render(
        cv=cv,
        sections=sections,
        socials=social_links(cv),
        has_pdf=pdf is not None and pdf.exists(),
        updated=dt.date.today().isoformat(),
    )

    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    (out / "index.html").write_text(html_out, encoding="utf-8")
    shutil.copy(ROOT / "site" / "style.css", out / "style.css")
    if pdf is not None and pdf.exists():
        shutil.copy(pdf, out / "resume.pdf")
    legacy = ROOT / "legacy"
    if legacy.exists():
        shutil.copytree(legacy, out / "legacy")
    print(f"Built {out / 'index.html'}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cv", default=str(ROOT / "cv.yaml"))
    parser.add_argument("--out", default=str(ROOT / "_site"))
    parser.add_argument("--pdf", default=None)
    args = parser.parse_args()
    build(Path(args.cv), Path(args.out), Path(args.pdf) if args.pdf else None)


if __name__ == "__main__":
    main()
