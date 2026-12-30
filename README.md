# 拾光家 · 家庭生活小助手

> 基于 **LangChain 1.x + RAG + 三层记忆** 的家庭智能体系统  
> 课程设计题目：**基于 LangChain 与 RAG 的“家庭生活小助手”智能体系统设计与实现**

**把琐碎交给助手，把时间留给家人。**

“拾光家”为虚构的「张先生一家」打造：会查家庭资料、会计算缴费与天气、会发提醒邮件、会记住成员长期偏好，也能对资料库外的问题明确说“不知道”。项目包含 **Nuxt 4 四页面前端**、**FastAPI 后端**、**create_agent 智能体 + 9 个工具**、**PGVectorStore + BGE 重排的 RAG 全流程**，以及 **InMemorySaver / PostgresSaver / PostgresStore + langmem** 三层记忆。

> 所有人物、电话、邮箱、地址、医疗与订单均为**虚构演示数据**；仓库不含任何真实 API Key、QQ 授权码或 `.env`。  
> 本机截图/自动化测试使用 `LLM_MODE=scripted`（无 Key 离线演示模型，工具、RAG 检索/重排、PostgreSQL、记忆均真实运行）；真实千问/DeepSeek 与真实 SMTP 需按 `.env` 填 Key/授权码后复测。

## 目录

| 目录 / 文件 | 内容 |
| --- | --- |
| [`01.项目源码/family-life-assistant/`](01.项目源码/family-life-assistant/) | 完整源码：后端、Nuxt 前端、数据、脚本、38 项 pytest、证据、截图、5 张信息图 |
| [`02.项目运行录屏/`](02.项目运行录屏/) | 3 分 52 秒中文配音演示视频 + 解说词/字幕 + 封面 |
| [`03.实习报告（小组一份）/`](03.实习报告（小组一份）/) | 毕业实习报告（23 页，docx + pdf） |
| [`04.项目实训AI使用记录表-已填写.xlsx`](04.项目实训AI使用记录表-已填写.xlsx) | 12 条 AI 协作记录（填写稿，请本人核对） |
| [`05.小组代码仓库链接.txt`](05.小组代码仓库链接.txt) | 仓库地址与本项目 Git 信息 |
| [`06.项目路演PPT-第X组-家庭生活小助手.pptx`](06.项目路演PPT-第X组-家庭生活小助手.pptx) / `.pdf` | 17 页答辩 PPT（含逐页演讲者备注）+ PDF |
| [`07.课程设计文档/`](07.课程设计文档/) | 系统设计文档（41 页）、测试报告（29 页）、运行说明、答辩讲稿 |
| [`交付说明.md`](交付说明.md) | 交付清单、占位符替换说明、验收摘要、提交前检查清单 |

项目详细说明（环境、配置、API、排障、已知限制）见 [`01.项目源码/family-life-assistant/README.md`](01.项目源码/family-life-assistant/README.md)；从零启动步骤见 [`07.课程设计文档/03_运行说明.md`](07.课程设计文档/03_运行说明.md)。

## 快速运行（详细步骤见运行说明）

```powershell
cd "01.项目源码/family-life-assistant"
conda env create -f environment.yml && conda activate shiguang-family
Copy-Item .env.example .env       # 无 Key 演示：保持 LLM_MODE=scripted；真实模型填 Key 并改 openai
docker compose up -d              # PostgreSQL 17 + pgvector（也需本机有 Docker）
# 下载 BGE 模型（约 2.6GB，魔塔社区）：
modelscope download --model BAAI/bge-base-zh-v1.5 --local_dir models/bge-base-zh-v1.5
modelscope download --model BAAI/bge-reranker-v2-m3 --local_dir models/bge-reranker-v2-m3
# 把 .env 的 EMBEDDING_MODEL_PATH / RERANKER_MODEL_PATH 指向 models/...
python backend/scripts/bootstrap_demo.py
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
# 新终端：
cd frontend; npm install; npm run dev   # http://127.0.0.1:3000
```

> 说明：`.env.example` 若仍为 `LLM_MODE=openai` 占位，请无 Key 时改为 `scripted`；模型权重、`.env`、`node_modules` 不入库。  
> 真实 Qwen / DeepSeek 与真实 QQ 邮箱授权码未在本机验证；上线前请按测试报告第 5.3 节复测。本机实测数据库为 PostgreSQL 19 + pgvector 1.0.0；仓库 `docker-compose.yml` 使用题目推荐的 `pgvector/pgvector:pg17`，首次 Docker 运行请确认镜像可用。

## 验收摘要

- **38 / 38 pytest 通过**；数据校验 **100 / 100 PASS**；知识库 **80 chunks / 12 章 28 节 / 10,889 汉字**
- RAG：`chunk_size=300 / overlap=100` → `bge-base-zh-v1.5` → PGVectorStore `k=20` → `bge-reranker-v2-m3` 精排 `top_n=5` → 阈值 **0.51** → 标签 Prompt/LCEL → 固定拒答
- 三层记忆：`InMemorySaver`（可切换）/ `PostgresSaver`（thread_id 完整对话）/ `PostgresStore + langmem`（`("family_profiles", member_id)` 长期画像）；重启持久化、跨 thread 召回、跨成员隔离均已验证
- 9 个工具：日期、天气、账单、成员、邮箱、提醒邮件、RAG、长期记忆读写
- 扩展：fastmcp + `langchain.mcp.MCPAdapter` 异步验证；`ConsoleCallbackHandler` 修复兼容后记录完整轨迹；`enable_search`；文档清洗 JSON；LCEL
- 正式证据：`01.项目源码/family-life-assistant/docs/evidence/`；19 张真实运行截图 `docs/assets/screenshots/`；5 张 2300px 信息图 `docs/assets/diagrams/`

## 提交前占位符

学号、姓名、班级、指导教师、`第X组` 为占位，请按本人信息替换；`04` AI 使用记录为填写稿，请本人核对后提交。详见 [`交付说明.md`](交付说明.md)。

---

*信息工程学院 · 计算机科学与技术 · 2026 年 12 月*
