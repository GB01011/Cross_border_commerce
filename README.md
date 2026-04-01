# 跨境电商系统（第1-5批）

当前版本已覆盖工程底座、商品管理闭环、竞品任务中心、AI 文案与知识库问答能力，并在第5批补齐异步问答任务、模板中心、合规规则与结构化输出能力。

## 目录结构

```
frontend/   Vue 3 + Element Plus 管理后台
backend/    FastAPI + JWT + 商品/竞品/AI/RAG 接口
infra/      Docker Compose 中间件编排
docs/       环境准备、批次验收清单、模型建议
```

## 已实现功能

### 后端能力（FastAPI）

- 健康检查接口：`GET /api/v1/health/live`、`GET /api/v1/health/ready`
- 登录鉴权：`POST /api/v1/auth/login`（JWT 签发与校验）
- 商品管理：`GET/POST/PUT/DELETE /api/v1/products`（分页、搜索、状态筛选、软删除）
- 图片上传：`POST /api/v1/products/upload-image`（jpg/jpeg/png/webp，大小限制）
- 商品导入增强：`/import/preview`、`/import/commit`、`/import/templates`（预览、映射、模板复用、失败行导出）
- 竞品任务中心：`/api/v1/competitors/tasks`（创建、执行、定时开始/停止、运行记录）
- AI 文案中心：`/api/v1/ai`（模型列表与切换、同步生成、异步任务、一键回填）
- AI 任务实时推送：`WS /api/v1/ai/ws/tasks/{task_id}`（阶段日志与状态推送）
- RAG 知识库：`/api/v1/rag`（会话管理、文件上传入库、问答、利润配置、会话停止/重试）
- RAG 异步问答任务：`/sessions/{id}/ask-async`、`/ask-tasks/{task_id}`、`/ws/ask-tasks/{task_id}`（进度、阶段日志、可停止）
- 分析模板中心：`/api/v1/rag/templates`（模板增删改查，按分析类别组织）
- 合规规则中心：`/api/v1/rag/compliance-rules`（规则增删改查，支持关键词命中扫描）
- 问答结构化输出：支持模板约束下的 JSON 输出提取与回传
- 报告导出：`POST /api/v1/rag/sessions/{session_id}/export`（Excel/Word）
- 数据层：SQLAlchemy + Pydantic 模型，默认 SQLite，可切换 PostgreSQL
- 多数据存储：SQLite + MongoDB（竞品快照）
- OpenAPI 文档：`/api/v1/docs`、`/api/v1/redoc`，支持契约导出

### 前端能力（Vue 3 + Element Plus）

- 登录页与路由守卫（未登录自动跳转）
- 管理后台布局（侧边导航 + 顶栏退出）
- 商品页闭环：新增、编辑、删除、分页、搜索、状态筛选
- 商品主图上传与预览
- 批量导入增强：预览样例、字段映射、模板保存与套用、失败行导出提示
- 竞品情报分析室：任务管理、任务执行与状态查看
- AI 文案中心：同步/异步生成、任务日志展示、结果回填
- 知识库问答：多会话、多文件上传、问答与引用片段、利润配置面板
- 知识库异步任务：任务进度、阶段日志、任务停止
- 模板中心：分析模板与合规规则可视化管理
- 合规分析模式：命中规则提示与可追溯输出
- 结构化输出查看：支持查看模型生成的结构化结果
- 数据库中心：公司数据 / 爬取之后的数据 / 其他

### 基础设施与工程化

- 前后端分离目录与模块化组织
- Docker Compose 中间件编排：PostgreSQL / Redis / MongoDB / MinIO
- Milvus 按 profile 可选启用
- 后端 Dockerfile
- 验收与实施文档（批次01-05）

## 快速启动（不含 Docker）

### 后端

1. 进入 backend 目录
2. 创建虚拟环境并安装依赖
3. 复制 .env.example 为 .env
4. 启动服务：`uvicorn app.main:app --reload --port 8000`

### 前端

1. 进入 frontend 目录
2. 安装依赖：`npm install`
3. 启动开发服务：`npm run dev`

## 启动中间件（需先安装 Docker Desktop）

在 infra 目录执行：

`docker compose --env-file .env.example up -d`

启用 Milvus（可选）：

`docker compose --profile milvus --env-file .env.example up -d`

## 验收文档

- docs/批次01-架构验收清单.md
- docs/批次02-商品基础闭环验收清单.md
- docs/批次03-竞品抓取与导入增强验收清单.md
- docs/批次04-AI文案与实时任务验收清单.md
- docs/批次05-RAG异步任务与模板合规验收清单.md
- docs/环境准备-Windows11-AMD780M.md
- docs/模型选型建议-跨境电商.md
