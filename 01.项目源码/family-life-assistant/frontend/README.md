# 拾光家 · Nuxt 前端

> 基于 LangChain 与 RAG 的家庭生活小助手 —— **把琐碎交给助手，把时间留给家人。**

这是「拾光家」的独立 Nuxt 4 前端，包含 **家庭首页 / 智能助手 / 家庭资料库 / 记忆中心** 四个页面。
所有内容均来自 FastAPI 后端接口（`docs/API_CONTRACT.md`），不在前端写死问答、资料或成员数据；
后端不可用时展示温和的错误说明与重试入口，不暴露异常栈。

- 视觉：暖奶油 `#F7F2E8` / 森林绿 `#213C33` / 赤陶橙 `#D86F45` / 暖金 `#E7B15F` / 鼠尾草绿 `#DDE8DC`
- 字体：`Noto Serif SC` 标题 + `Noto Sans SC` 正文（本机系统字体栈，不依赖外网字体/图片）
- 图标：`lucide-vue-next`；品牌标记、首页插画、favicon 均为自绘 inline SVG
- 工程：Nuxt 4.7.1 + Vue 3.5 + Vue Router 5、`ssr: true`、`pages/` 路由、`runtimeConfig.public.apiBase`
- 无障碍：`lang="zh-CN"`、跳转主内容链接、键盘可达、`focus-visible`、`prefers-reduced-motion`、`aria-live`

## 快速开始

环境要求：Node.js `^22.22.3 || ^24.15.0 || >=26`（Nuxt 4.7 的要求；本次使用 Node 24.18.0 / npm 11），以及运行在 `http://127.0.0.1:8000` 的 FastAPI 后端。

```powershell
# 1. 在 frontend 目录安装依赖（会执行 nuxt prepare）
cd "01.项目源码/family-life-assistant/frontend"
npm install

# 2. 可选：配置后端地址（不配置时默认 http://127.0.0.1:8000）
Copy-Item .env.example .env

# 3. 开发模式（固定 127.0.0.1:3000）
npm run dev

# 4. 生产构建 / 启动
npm run build
npm run start
```

- 开发地址：<http://127.0.0.1:3000>
- `npm run start` 使用 `.output/server/index.mjs`，默认端口 3000；可用 `$env:PORT=3000; npm run start` 指定端口。
- 后端需允许 CORS 来源 `http://127.0.0.1:3000`（与 `http://localhost:3000`）；`docs/API_CONTRACT.md` 已约定 FastAPI 放行这两个来源。
- 启动后端（参考 `backend/app/main.py` 文件头）：

```powershell
uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

## 环境变量

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `NUXT_PUBLIC_API_BASE` | `http://127.0.0.1:8000` | FastAPI 服务根地址，浏览器与 SSR 均通过它请求接口 |

复制 `.env.example` 为 `.env` 后修改即可；也支持直接设置同名系统环境变量。**不要把任何真实 API Key 写进前端或 `.env`**。

## 页面与接口

| 路由 | 页面 | 主要能力 | 调用的接口 |
| --- | --- | --- | --- |
| `/` | 家庭首页 | Hero 手绘插画与天气便签、家庭数据、成员、今日安排时间线、待缴费与日程、快捷提问（带 `prompt` + `member` 跳转助手并自动发送）、最近家庭画像、健康状态小徽标 | `GET /api/home`、`GET /api/health` |
| `/assistant` | 智能助手 | 成员切换、会话列表与新建会话（`${memberId}-xxxxxx`）、历史加载、聊天发送（Enter / Shift+Enter / 输入法防误触 / 发送中防重复）、空状态、打字态、工具执行轨迹折叠、引用来源卡片、发送失败重试、长期画像与记忆边界、`thread_id` 复制、响应 `mode=scripted` 时显示离线演示提示、从 URL 的 `prompt` + `member` 自动发送 | `GET /api/members`、`GET /api/health`、`GET /api/tools`、`GET /api/rag/overview`、`GET /api/chat/history`、`POST /api/chat`、`GET /api/memory/{id}` |
| `/library` | 家庭资料库 | 概览（章节/小节/片段/维度/模型链路/向量库）、资料目录手风琴、RAG 提问与示例、回答引用上标、`fallback` 专属样式、Top5 精排来源（分数、片段、展开原文）、`k=20 → top_n=5` 流程与各步耗时、默认收起可展开的 20 条粗召回 | `GET /api/rag/overview`、`POST /api/rag/ask` |
| `/memory` | 记忆中心 | 三种记忆模型卡片（InMemorySaver / PostgresSaver / PostgresStore + langmem）、`/api/health` 当前后端状态、长记忆与完整对话边界对照、按成员查看长期画像、按 `thread_id` 查看完整对话（含工具轨迹/来源/空会话态）、自定义 `thread_id`、去助手聊聊 CTA | `GET /api/members`、`GET /api/health`、`GET /api/memory/{id}`、`GET /api/chat/history` |

### 额外支持的查询参数（增量能力，不影响契约）

- `/assistant?member=grandpa&prompt=...`：从首页快捷提问/链接带入成员与问题，自动发送一次后清除 `prompt`，保留 `member`（必要时保留 `thread`）。
- `/assistant?member=dad&thread=dad-m4x2k9`：直接打开某个历史会话（记忆中心「在助手中继续」会用到）。
- `/memory?member=dad&thread=dad`：直接定位到某个成员画像与某个 thread 的对话存档。
- `thread_id` 由前端生成时形如 `dad-m4x2k9`（保留 `memberId` 前缀，便于复用长期记忆）；后端也允许 `thread_id` 使用冒号，记忆中心的手动查询输入框已兼容 `[A-Za-z0-9_.:-]`，最长 64 字符。

### 前端与契约的实现口径

- 对话请求体严格为 `{ message, member_id, thread_id }`；`/api/chat/history` 同时传 `thread_id` 与 `member_id`；`/api/rag/ask` 仅传 `{ question }`。
- 离线演示模式提示由 **响应 / 健康检查 / 历史消息中的 `mode === 'scripted'`** 驱动；切换到 `openai` 时不会显示该提示，也不存在写死的“演示模式”分支。
- 首页健康徽标将 `status: "ok"` 显示为「服务在线」，`status: "degraded"` 显示为「服务已连接」（例如数据库降级时后端仍可访问），`mode` 同步显示「离线演示模式 / 在线大模型」。
- 首页快捷提问数量、成员数量、今日安排、待缴费条数均为动态渲染（真实后端当前返回 80 个 chunks、6 条快捷提问、6 条 upcoming、6 条 today_schedule，布局均可自适应）；资料库的章/节/片段数同样来自接口。
- RAG 的 Top5 来源取 `sources`（与 `rerank` 同源），粗召回取 `coarse`；`rerank` 数组本身不再单独渲染。
- 回答正文先做完整 HTML 转义，再把 `[片段N]` 渲染成小上标（`renderAnswer`），不会把后端文本当 HTML 执行。
- `/api/tools` 用于助手页的“N 件工具可调用”小徽标（hover 可见工具说明）；工具调用轨迹本身以每次响应/历史里的 `tool_calls` 为准。
- 所有接口错误统一经 `getApiErrorInfo` 转换为可读中文（含 404/422/503、网络不可达），没有裸露异常栈或后端 URL 之外的敏感信息。

## 目录结构

```text
frontend/
├─ app.vue                    # <NuxtLayout><NuxtPage /></NuxtLayout>
├─ nuxt.config.ts             # ssr、runtimeConfig、css、app head（zh-CN / SEO / favicon）、页面转场
├─ package.json / package-lock.json
├─ tsconfig.json
├─ .env.example / .gitignore
├─ layouts/
│  └─ default.vue             # 顶部悬浮导航 + 主内容 + 深色页脚 + 跳转主内容
├─ pages/
│  ├─ index.vue               # 家庭首页
│  ├─ assistant.vue           # 智能助手（三栏：成员/会话、聊天、长期画像）
│  ├─ library.vue             # 家庭资料库（提问、检索链路、Top5、粗召回、目录）
│  └─ memory.vue              # 记忆中心（三种记忆、边界、长期画像、对话存档）
├─ components/
│  ├─ BrandMark.vue           # 屋顶 + 太阳 + 小窗 品牌标记
│  ├─ HeroIllustration.vue    # 首页手绘感 inline SVG（小屋/太阳/绿植/三张便签）
│  ├─ SiteHeader.vue          # 导航、家庭胶囊、移动端菜单
│  ├─ SiteFooter.vue          # 深色页脚
│  ├─ MemberAvatar.vue        # 成员头像（颜色取自接口 color）
│  ├─ ApiIcon.vue             # 契约 icon 枚举 → lucide 图标
│  ├─ ErrorNotice.vue         # 温和错误态 + 重试（支持 compact）
│  ├─ ToolTrace.vue           # 工具执行轨迹（默认折叠）
│  ├─ ChatSources.vue         # 引用来源卡片
│  └─ ArchiveMessage.vue      # 记忆中心对话存档消息
├─ composables/
│  └─ useFamilyApi.ts         # 统一 $fetch 客户端（apiBase、超时、路由封装）
├─ utils/
│  ├─ api.ts                  # 错误文案归一化、toResult 安全信封
│  └─ format.ts               # 时间/耗时/分数/金额/引用上标/thread_id 生成等
├─ types/
│  └─ api.ts                  # API 契约类型
├─ assets/css/main.css        # 设计令牌、reset、字体、共享组件与动效、响应式、reduced-motion
├─ public/favicon.svg         # 自绘 SVG favicon
└─ .preview/                  # 开发期 1440 / 1280 / 1024 / 768 / 390 检查截图（仅作参考，非构建产物）
```

## 交互与验收自查

- `npm run build` 成功（Nuxt 4.7.1 / Nitro node-server 产物在 `.output/`）。
- `npm run dev` 固定 `127.0.0.1:3000`；`npm run start` 可启动生产产物。
- 浏览器实拍（Edge headless / Playwright）覆盖：1440×900、1280×900、1024×768、768×1024、390×844；四页均无横向溢出、无控制台错误。
- 功能自查通过：
  - 首页快捷提问 → `/assistant?prompt=...&member=...` 自动发送并清除 `prompt`；
  - 新建会话生成 `child-xxxxxx` 形式的 `thread_id`，发送后切走再切回可恢复该 thread 历史；切成员加载各自历史与画像，新会话不清空长期画像；
  - Enter 发送、Shift+Enter 换行、输入法组合态不误发、发送中按钮禁用；
  - 模拟 `POST /api/chat` 网络失败 → 用户气泡标记「发送失败」+ 错误说明 + 重试 → 成功后恢复，无重复用户消息；
  - 资料库：示例提问、回答上标、Top5 来源展开原文、粗召回 20 条折叠/展开、`fallback` 专有样式、空输入校验、模型链路与耗时展示；
  - 记忆中心：成员画像切换、thread 切换、自定义 `thread_id`、空会话态、「在助手中继续」深链。
- 截图位于 `frontend/.preview/`，仅作开发过程参考；主代理可基于真实后端重新拍摄正式截图。

## 开发期说明与清理

- 开发时曾用临时 mock API（`frontend/.preview-tools/`）按契约验证 UI 与异常态；**交付前已整体删除**，不进入源码包，交付版本不依赖任何 mock 数据。
- `.env`、`node_modules/`、`.nuxt/`、`.output/`、`.preview-tools/` 均已在 `.gitignore` 中排除；保留 `package-lock.json` 以保证依赖可复现。
- `node_modules`、`.nuxt`、`.output` 仅为本机运行/构建产物，不应提交源码包；若需重新构建，执行 `npm install && npm run build`。
- 前端不调用任何付费 LLM API、不保存密钥；所有模型调用由 FastAPI 后端完成。
