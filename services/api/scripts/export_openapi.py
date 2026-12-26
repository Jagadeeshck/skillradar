"""Export the FastAPI OpenAPI schema to packages/shared/openapi.json (no database needed)."""
import json
import os
import sys
from pathlib import Path

API_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = API_ROOT.parents[1]
sys.path.insert(0, str(API_ROOT))
os.environ.setdefault("ELASTIC_APM_ENABLED", "false")

from app.main import app  # noqa: E402


def main() -> None:
    target = REPO_ROOT / "packages" / "shared" / "openapi.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Wrote {target}")


if __name__ == "__main__":
    main()
