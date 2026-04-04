import json
import sys
from datetime import datetime
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.main import app  # noqa: E402


def _assert_ok(resp, step: str) -> None:
    if resp.status_code >= 400:
        raise RuntimeError(f"{step} failed: {resp.status_code} {resp.text}")


def main() -> None:
    client = TestClient(app)

    live = client.get("/api/v1/health/live")
    ready = client.get("/api/v1/health/ready")
    _assert_ok(live, "health live")
    _assert_ok(ready, "health ready")

    login = client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"})
    _assert_ok(login, "login")
    token = login.json().get("access_token")
    headers = {"Authorization": f"Bearer {token}"}

    suffix = datetime.now().strftime("%Y%m%d%H%M%S")
    sku = f"B7-RG-{suffix}"

    create_product = client.post(
        "/api/v1/products",
        headers=headers,
        json={
            "sku_code": sku,
            "title_zh": "批次7回归商品",
            "title_en": "Batch7 Regression Product",
            "price": 39.9,
            "currency": "USD",
            "stock": 11,
            "status": "draft",
            "description": "batch7 regression product",
        },
    )
    _assert_ok(create_product, "create product")
    product_id = create_product.json().get("id")

    list_products = client.get("/api/v1/products?page=1&size=10", headers=headers)
    _assert_ok(list_products, "list products")

    upload_image = client.post(
        "/api/v1/products/upload-image",
        headers=headers,
        files={"file": ("demo.png", b"fake-image-bytes", "image/png")},
    )
    _assert_ok(upload_image, "upload product image")

    upload_asset = client.post(
        "/api/v1/database/assets/upload",
        headers=headers,
        data={"category": "other", "note": "batch7"},
        files={"file": ("asset.txt", b"batch7-asset", "text/plain")},
    )
    _assert_ok(upload_asset, "upload data asset")

    create_task = client.post(
        "/api/v1/competitors/tasks",
        headers=headers,
        json={
            "name": f"batch7-task-{suffix}",
            "platform": "amazon",
            "asin_inputs": ["B0B8R6Q9Y1"],
            "link_inputs": [],
            "keyword_inputs": ["wireless earbuds"],
            "interval_minutes": 10,
            "max_items": 10,
            "retry_times": 1,
            "use_playwright": False,
            "crawl_engine": "scrapy",
        },
    )
    _assert_ok(create_task, "create competitor task")

    list_tasks = client.get("/api/v1/competitors/tasks", headers=headers)
    _assert_ok(list_tasks, "list competitor tasks")

    diagnostics = client.get("/api/v1/multimodal/diagnostics", headers=headers)
    _assert_ok(diagnostics, "multimodal diagnostics")

    openapi = client.get("/api/v1/openapi.json")
    _assert_ok(openapi, "openapi json")

    result = {
        "success": True,
        "product_id": product_id,
        "product_image_url": upload_image.json().get("file_url"),
        "asset_id": upload_asset.json().get("id"),
        "competitor_task_id": create_task.json().get("id"),
        "multimodal_open_clip_ready": diagnostics.json().get("open_clip_ready"),
        "openapi_paths": len((openapi.json() or {}).get("paths", {})),
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
