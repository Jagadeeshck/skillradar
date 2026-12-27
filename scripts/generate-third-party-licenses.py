#!/usr/bin/env python3
"""Generate THIRD_PARTY_LICENSES.md (standard library only).

Python runtime: a clean virtual environment installs services/api/requirements.txt and the licence of every
installed distribution is read with importlib.metadata (licence expression, then licence field, then classifiers).
Node: `pnpm list --prod --depth Infinity --json --filter <package>` lists the production closure of each workspace
package and the licence comes from each package's own package.json.

Usage (from the repository root, after `pnpm install`):
    python3 scripts/generate-third-party-licenses.py            # write THIRD_PARTY_LICENSES.md
    python3 scripts/generate-third-party-licenses.py --check    # exit 1 when the file is out of date
Options:
    --node-root DIR   directory where pnpm install was run (default: repository root)
    --venv DIR        reuse an existing virtual environment instead of creating a temporary one
                      (it must contain only what services/api/requirements.txt installs)
The Generated date line is ignored by --check. Both modes need network access to install the Python packages
unless --venv is given.
"""
from __future__ import annotations

import argparse
import datetime
import json
import re
import subprocess
import sys
import tempfile
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "THIRD_PARTY_LICENSES.md"
REQUIREMENTS = ROOT / "services" / "api" / "requirements.txt"
SKIP_PYTHON = {"pip", "setuptools", "wheel"}
NODE_SECTIONS = (
    ("Web production dependencies", "skillradar-web"),
    ("Mobile production dependencies", "@skillradar/mobile"),
    ("Shared package production dependencies", "@skillradar/shared"),
    ("Extension production dependencies", "@skillradar/extension"),
)
OWN_PREFIX = "@skillradar/"

HEADER = """# Third-party software notices
SkillRadar is proprietary software of KJC InfoTech Limited (see `LICENSE`). It depends on
third-party components, each under its own license. Their licenses are not changed by the
SkillRadar license.
"""
GENERATED = "Generated {date} from the API `requirements.txt` closure (installed in a clean virtual environment) and the production dependencies of `apps/web`, `apps/mobile`, `apps/extension` and `packages/shared`. Regenerate on dependency changes with `make licenses` (or `python3 scripts/generate-third-party-licenses.py` after `pnpm install`). `make licenses-check` fails when the file is out of date."
NOTES = (
    "- **psycopg / psycopg-binary (LGPL-3.0)**: installed as separate libraries and not modified or statically linked, so users can replace them.",
    "- **fpdf2 (LGPL-3.0-only)**: used as a separate, unmodified library for PDF generation, so users can replace it.",
    "- **Liberation Sans 2.1.5 (SIL OFL 1.1)**: Regular and Bold fonts bundled in `services/api/app/assets/fonts` with their license text, used for generated CV and letter PDFs.",
    "- **sharp (Apache-2.0)**: a root development dependency that renders brand image files. It is not part of the shipped apps, and it is not in the production tables below.",
    "- **Platform-specific binaries** (packages that declare an operating system or CPU, such as `@next/swc-*`, `lightningcss-*` and `@img/sharp-*`) are left out of the tables, because the installed set differs per platform. They are published with their parent packages under the parent's license. The exception is `@img/sharp-libvips-*` (LGPL-3.0-or-later), a prebuilt libvips pulled in by the image tooling and used as a separate, unmodified library.",
    "- **Elasticsearch**: a separate product run from the official Elastic images under the Elastic license that applies to the deployment. It is not distributed with SkillRadar.",
    "- **Local AI models** pulled through Ollama are not distributed with SkillRadar. Each model's own license applies to its use.",
)

PY_COLLECT = r"""
import json, importlib.metadata as md
rows = []
for d in md.distributions():
    m = d.metadata
    name = m["Name"]
    expr = (m.get("License-Expression") or "").strip()
    lic = (m.get("License") or "").strip()
    classifiers = [c.split("::")[-1].strip() for c in (m.get_all("Classifier") or []) if c.startswith("License ::")]
    classifiers = [c for c in classifiers if c != "OSI Approved"]
    if expr:
        value = expr
    elif lic and len(lic) <= 80 and "\n" not in lic and lic.upper() != "UNKNOWN":
        value = lic
    elif classifiers:
        value = " / ".join(classifiers)
    else:
        value = "UNKNOWN"
    rows.append([name, m["Version"], value])
print(json.dumps(rows))
"""


def run(cmd: list[str], cwd: Path | None = None) -> str:
    result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if result.returncode != 0:
        sys.exit(f"command failed: {' '.join(cmd)}\n{result.stderr.strip()[-2000:]}")
    return result.stdout


def venv_python(directory: Path) -> Path:
    return directory / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def python_rows(existing: Path | None) -> list[tuple[str, str, str]]:
    def collect(directory: Path) -> list[tuple[str, str, str]]:
        rows = json.loads(run([str(venv_python(directory)), "-c", PY_COLLECT]))
        return [(n, v, lic) for n, v, lic in rows if n.lower() not in SKIP_PYTHON]

    if existing is not None:
        return collect(existing)
    with tempfile.TemporaryDirectory(prefix="skr-licenses-") as tmp:
        env_dir = Path(tmp) / "venv"
        venv.create(env_dir, with_pip=True)
        run([str(venv_python(env_dir)), "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "-r", str(REQUIREMENTS)])
        return collect(env_dir)


def node_license(data: dict) -> str:
    value = data.get("license")
    if value is None and data.get("licenses"):
        value = data["licenses"]
    if isinstance(value, dict):
        value = value.get("type")
    if isinstance(value, list):
        value = " OR ".join(str(item.get("type", item)) if isinstance(item, dict) else str(item) for item in value)
    return str(value).strip() if value else "UNKNOWN"


def installed_package(package_json: Path) -> dict | None:
    """The package.json content, or None when the package is not installed here or is a platform-specific binary."""
    try:
        data = json.loads(package_json.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return None if data.get("os") or data.get("cpu") else data


def node_rows(node_root: Path, package: str) -> list[tuple[str, str, str]]:
    out = run(["pnpm", "list", "--prod", "--depth", "Infinity", "--json", "--filter", package], cwd=node_root)
    found: dict[tuple[str, str], str] = {}

    def walk(node: dict) -> None:
        for name, info in (node.get("dependencies") or {}).items():
            path = info.get("path")
            if not name.startswith(OWN_PREFIX) and path:
                data = installed_package(Path(path) / "package.json")
                if data is not None:
                    found[(name, str(info.get("version", "")))] = node_license(data)
            walk(info)

    for root in json.loads(out):
        walk(root)
    return [(name, version, lic) for (name, version), lic in found.items()]


def table(title: str, rows: list[tuple[str, str, str]]) -> str:
    rows = sorted(rows, key=lambda r: (r[0].lower(), r[1]))
    lines = [f"## {title} ({len(rows)})"]
    if not rows:
        lines.append("No production dependencies.")
        return "\n".join(lines)
    lines += ["| Package | Version | License |", "|---|---|---|"]
    lines += [f"| {name} | {version} | {lic.replace('|', '/')} |" for name, version, lic in rows]
    return "\n".join(lines)


def render(date: str, python: list[tuple[str, str, str]], node: list[tuple[str, list[tuple[str, str, str]]]]) -> str:
    everything = python + [row for _, rows in node for row in rows]
    mpl = sorted({name for name, _, lic in everything if "MPL" in lic.upper() or "Mozilla" in lic})
    notes = list(NOTES)
    if mpl:
        notes.insert(2, f"- **{', '.join(mpl)} (MPL-2.0)**: unmodified.")
    parts = [HEADER.rstrip("\n"), GENERATED.format(date=date), "## Notes", "\n".join(notes), table("Python runtime", python)]
    parts += [table(title, rows) for title, rows in node]
    return "\n".join(parts) + "\n"


def without_date(text: str) -> str:
    return re.sub(r"^Generated \d{4}-\d{2}-\d{2} ", "Generated DATE ", text, flags=re.MULTILINE)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="exit 1 when the file would change")
    parser.add_argument("--node-root", type=Path, default=ROOT)
    parser.add_argument("--venv", type=Path, default=None)
    args = parser.parse_args()
    python = python_rows(args.venv)
    node = [(title, node_rows(args.node_root, package)) for title, package in NODE_SECTIONS]
    unknown = [name for name, _, lic in python + [r for _, rows in node for r in rows] if lic == "UNKNOWN"]
    if unknown:
        print("Licence not found for: " + ", ".join(sorted(set(unknown))), file=sys.stderr)
    text = render(datetime.date.today().isoformat(), python, node)
    if args.check:
        current = OUTPUT.read_text(encoding="utf-8") if OUTPUT.exists() else ""
        if without_date(current) != without_date(text):
            print("THIRD_PARTY_LICENSES.md is out of date. Run `make licenses`.", file=sys.stderr)
            return 1
        print("THIRD_PARTY_LICENSES.md is up to date.")
        return 0
    OUTPUT.write_text(text, encoding="utf-8")
    print(f"Wrote {OUTPUT.relative_to(ROOT)}: {len(python)} Python packages, " + ", ".join(f"{len(rows)} in {title.lower()}" for title, rows in node))
    return 0


if __name__ == "__main__":
    sys.exit(main())
