# 批次05 RAG异步任务与模板合规验收清单

## 本批完成目标

1. RAG 问答支持异步任务执行（可查询进度与阶段日志）
2. 异步问答任务支持停止与实时状态推送
3. 分析模板中心（按类别管理模板，支持增删改查）
4. 合规规则中心（规则增删改查与启停）
5. 合规分析模式支持规则命中扫描与风险提示
6. 问答结果支持结构化输出提取与展示
7. 会话报告支持 Excel/Word 导出

## 验收入口

1. 前端：http://127.0.0.1:5173
2. 后端文档：http://127.0.0.1:8000/api/v1/docs

## 功能验收步骤

1. 登录后进入知识库问答页面，创建会话并上传文件。
2. 在分析模式中选择任意模式，点击发送并观察异步任务开始执行。
3. 验证任务状态可从 running 变为 success/failed/stopped。
4. 在任务日志区域确认可看到阶段进度与提示文本。
5. 任务执行中点击停止，确认任务状态切换为 stopped。
6. 打开模板中心，新建分析模板并保存，再次问答时选择该模板。
7. 在模板中心新建或编辑合规规则，切换到合规模式提问。
8. 确认结果中包含规则命中信息与风险提示（若命中关键词）。
9. 在消息中点击查看结构化输出，确认可查看 JSON 结果。
10. 点击导出 Excel/Word，确认返回可下载文件链接。

## 核心接口

1. POST /api/v1/rag/sessions/{session_id}/ask-async
2. GET /api/v1/rag/ask-tasks/{task_id}
3. POST /api/v1/rag/ask-tasks/{task_id}/stop
4. WS /api/v1/rag/ws/ask-tasks/{task_id}
5. GET /api/v1/rag/templates
6. POST /api/v1/rag/templates
7. PUT /api/v1/rag/templates/{template_id}
8. DELETE /api/v1/rag/templates/{template_id}
9. GET /api/v1/rag/compliance-rules
10. POST /api/v1/rag/compliance-rules
11. PUT /api/v1/rag/compliance-rules/{rule_id}
12. DELETE /api/v1/rag/compliance-rules/{rule_id}
13. POST /api/v1/rag/sessions/{session_id}/export

## 自动回归建议

1. 验证 ask-async 在 3 种模式下可稳定返回并落库。
2. 验证 stop 接口在运行中任务可中断且日志完整。
3. 验证模板删除后不会影响历史消息读取。
4. 验证合规规则启停后，命中结果会随之变化。
5. 验证导出文件可访问且内容包含最近问答记录。

## 已知说明

1. 合规命中依赖规则关键词与检索文本，命中率受资料质量影响。
2. 结构化输出为尽力提取，若模型未输出合法 JSON 将返回空。
3. 大文件与复杂问题可能增加异步任务耗时，建议结合超时配置调优。
