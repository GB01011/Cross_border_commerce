from pathlib import Path
import json

from app.main import app


def export_openapi() -> Path:
    target = Path(__file__).resolve().parents[2] / "openapi" / "openapi.v1.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(app.openapi(), ensure_ascii=False, indent=2), encoding="utf-8")
    return target


if __name__ == "__main__":
    output = export_openapi()
    print(f"OpenAPI exported to: {output}")
