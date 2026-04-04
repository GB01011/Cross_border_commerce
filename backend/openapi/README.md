# OpenAPI 契约目录

本目录用于保存后端自动导出的接口契约文件，作为版本基线。

## 使用方式

- 导出基线：`python scripts/export_openapi_contract.py`
- 校验漂移：`python scripts/validate_openapi_contract.py`

当校验失败时，会在本目录生成 `openapi.current.json` 便于比对差异。

建议在接口变更时执行导出脚本，并在评审中确认差异。
