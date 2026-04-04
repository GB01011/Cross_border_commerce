from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.contracts.export_openapi import export_openapi


if __name__ == "__main__":
    target = export_openapi()
    print(f"[ok] OpenAPI baseline exported: {Path(target).resolve()}")
