import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.main import app


def _canonical(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def main() -> int:
    repo_root = Path(__file__).resolve().parents[1]
    baseline = repo_root / "openapi" / "openapi.v1.json"
    if not baseline.exists():
        print(f"[error] Baseline missing: {baseline}")
        print("[hint] run: python scripts/export_openapi_contract.py")
        return 2

    baseline_data = json.loads(baseline.read_text(encoding="utf-8"))
    current_data = app.openapi()

    if _canonical(baseline_data) == _canonical(current_data):
        print("[ok] OpenAPI contract validation passed")
        return 0

    current_target = repo_root / "openapi" / "openapi.current.json"
    current_target.write_text(json.dumps(current_data, ensure_ascii=False, indent=2), encoding="utf-8")
    print("[error] OpenAPI contract drift detected")
    print(f"[hint] current schema saved to: {current_target}")
    print("[hint] if changes are expected, re-export baseline: python scripts/export_openapi_contract.py")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
