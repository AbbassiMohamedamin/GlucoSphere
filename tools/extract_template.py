"""Unpack the design template into readable source, as a porting reference.

``template/Diabetes Platform Template(1).html`` is a self-extracting "board"
file from a design tool, not hand-written HTML. Of its 2.5 MB, only about
385 KB is real source: the rest is React UMD, a generated ``dc-runtime`` and
three woff2 subsets, each duplicated once per page.

Structure::

    <script type="__bundler/manifest">   13 entries, gzip + base64
      └─ each entry is ITSELF a bundle
           <script type="__bundler/manifest">   6 entries (3 JS + 3 woff2)
           <script type="__bundler/template">   <- the actual page source

The inner template uses a small directive dialect that maps onto JSX:

    {{expr}}                     ->  {expr}
    sc-camel-on-click            ->  onClick   (any sc-camel-* -> camelCase)
    <sc-for list="{{a}}" as="x"> ->  a.map(x => ...)
    <sc-if value="{{flag}}">     ->  {flag && ...}
    <sc-raw-select>              ->  <select>
    <helmet>                     ->  document head

Output goes to ``frontend/.template-src/`` (git-ignored). Nothing here runs at
build time; it exists so the port can be checked against the original.
"""

from __future__ import annotations

import argparse
import base64
import gzip
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TEMPLATE = ROOT / "template" / "Diabetes Platform Template(1).html"
DEFAULT_OUT = ROOT / "frontend" / ".template-src"

_SCRIPT = r'<script type="__bundler/{kind}"[^>]*>(.*?)</script>'


def _section(html: str, kind: str) -> str | None:
    match = re.search(_SCRIPT.format(kind=kind), html, re.S)
    if match is None:
        return None
    body = match.group(1).strip()
    # The inner template is stored as a JSON string literal, so it arrives with
    # \" escapes and / for every slash. Decode it, or the "HTML" is an
    # unreadable escaped blob rather than markup.
    if body.startswith('"'):
        try:
            return json.loads(body)
        except json.JSONDecodeError:
            pass
    return body


def _inflate(entry: dict) -> str:
    raw = base64.b64decode(entry["data"])
    if entry.get("compressed"):
        raw = gzip.decompress(raw)
    return raw.decode("utf-8", errors="replace")


def _page_name(source: str, fallback: str) -> str:
    """Name the file after the page's own heading.

    A page does not link to itself, so the route graph cannot identify it, and
    these pages carry no <title>. The h1 is the only thing that names each
    screen ("Sign in", "Profile bot", "Bloodstream Run").
    """
    for pattern in (
        r"<helmet[^>]*>.*?<title>(.*?)</title>",
        r"<h1[^>]*>([^<]{3,60})",
    ):
        match = re.search(pattern, source, re.S)
        if match:
            text = re.sub(r"\s+", " ", match.group(1)).strip().rstrip(",")
            slug = re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-").lower()
            if slug:
                return slug[:48]
    return fallback


def extract(template: Path, out_dir: Path) -> list[Path]:
    html = template.read_text(encoding="utf-8")
    manifest_text = _section(html, "manifest")
    if manifest_text is None:
        raise SystemExit(f"{template.name} has no __bundler/manifest section")

    manifest = json.loads(manifest_text)
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    index: list[dict] = []

    for position, (uid, entry) in enumerate(manifest.items(), start=1):
        inner_html = _inflate(entry)
        source = _section(inner_html, "template")
        if source is None:
            print(f"  [{position:2d}] {uid[:8]}: no inner template, skipped")
            continue

        # Which other pages it links to: that is the route graph.
        links = sorted(set(re.findall(r"([A-Za-z]+)\.dc\.html", source)))
        name = _page_name(source, f"page_{position:02d}")
        path = out_dir / f"{position:02d}_{name}.html"
        path.write_text(source, encoding="utf-8")
        written.append(path)
        index.append({
            "file": path.name, "uuid": uid, "links_to": links,
            "bytes": len(source),
        })
        print(f"  [{position:2d}] {path.name:34s} {len(source):>7,d} B  "
              f"-> {', '.join(links[:4])}")

    (out_dir / "index.json").write_text(
        json.dumps(index, indent=2), encoding="utf-8"
    )
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--template", type=Path, default=DEFAULT_TEMPLATE)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()

    if not args.template.exists():
        raise SystemExit(f"template not found: {args.template}")

    print(f"unpacking {args.template.name} -> {args.out}")
    written = extract(args.template, args.out)
    total = sum(path.stat().st_size for path in written)
    print(f"\n{len(written)} pages, {total:,} bytes of real source "
          f"(from a {args.template.stat().st_size:,} byte file)")


if __name__ == "__main__":
    main()
