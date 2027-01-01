#!/usr/bin/env bash
# Check relative links, images and #anchors in README.md and docs/**/*.md.
# Usage: bash scripts/check-doc-links.sh [repo-root]   (defaults to the repo containing this script)
set -euo pipefail

ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"

python3 - "$ROOT" <<'PY'
import re
import sys
from pathlib import Path
from urllib.parse import unquote

root = Path(sys.argv[1]).resolve()
files = [p for p in [root / "README.md", *sorted((root / "docs").rglob("*.md"))] if p.is_file()]

FENCE = re.compile(r"^\s*(```|~~~)")
INLINE_CODE = re.compile(r"`[^`\n]*`")
LINK = re.compile(r"!?\[[^\]\n]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
HTML_REF = re.compile(r"""(?:src|href)=["']([^"']+)["']""")
HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")


def slug(text):
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = INLINE_CODE.sub(lambda m: m.group(0).strip("`"), text)
    text = re.sub(r"<[^>]+>", "", text).strip().lower()
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


def prose(path):
    """Yield (lineno, text) for lines outside fenced code blocks."""
    fence = None
    for no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        m = FENCE.match(line)
        if m:
            if fence is None:
                fence = m.group(1)
            elif m.group(1) == fence:
                fence = None
            continue
        if fence is None:
            yield no, line


anchor_cache = {}


def anchors(path):
    if path not in anchor_cache:
        seen, found = {}, set()
        for _, line in prose(path):
            m = HEADING.match(line)
            if not m:
                continue
            s = slug(m.group(2))
            n = seen.get(s, 0)
            seen[s] = n + 1
            found.add(s if n == 0 else f"{s}-{n}")
        anchor_cache[path] = found
    return anchor_cache[path]


errors = []
for f in files:
    rel = f.relative_to(root)
    for no, line in prose(f):
        stripped = INLINE_CODE.sub("", line)
        targets = LINK.findall(stripped) + HTML_REF.findall(stripped)
        for target in targets:
            if re.match(r"^(https?:|mailto:|tel:|data:)", target):
                continue
            path_part, _, frag = target.partition("#")
            path_part = unquote(path_part.split("?")[0])
            dest = f if path_part == "" else (f.parent / path_part).resolve()
            if path_part and not dest.exists():
                errors.append(f"{rel}:{no}: missing file or directory: {target}")
                continue
            if frag and dest.is_file() and dest.suffix.lower() == ".md":
                if unquote(frag).lower() not in anchors(dest):
                    errors.append(f"{rel}:{no}: missing anchor: {target}")

for e in errors:
    print(e)
print(f"checked {len(files)} files, {len(errors)} broken link(s)")
sys.exit(1 if errors else 0)
PY
