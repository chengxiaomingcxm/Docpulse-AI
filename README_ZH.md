# DocPulse AI — 企业级智能文档提取（IDP）与人工校对工作台

[![English](https://img.shields.io/badge/Language-English-indigo.svg)](./README.md)
[![简体中文](https://img.shields.io/badge/语言-简体中文-blue.svg)](./README_ZH.md)
![React 19](https://img.shields.io/badge/前端-React%2019%20%2B%20TypeScript%20%2B%20Tailwind%20v4-38bdf8)
![FastAPI](https://img.shields.io/badge/后端-Python%20FastAPI%20%2B%20pypdfium2-10b981)
![AI 引擎](https://img.shields.io/badge/AI-模型无关%20%7C%20会话级%20BYOK%20(OpenAI%20%C2%B7%20Gemini%20%C2%B7%20Claude%20%C2%B7%20私有化)-8b5cf6)
![安全防护](https://img.shields.io/badge/安全-SSRF%20防护%20%C2%B7%20HMAC--SHA256%20Webhook-059669)
![Docker](https://img.shields.io/badge/部署-单容器一键私有化部署-2496ed)
[![CI](https://github.com/chengxiaomingcxm/Docpulse-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/chengxiaomingcxm/Docpulse-AI/actions/workflows/ci.yml)

**DocPulse AI** 是一套面向团队私有化落地的 **AI 智能文档处理（IDP）与人工校对（Human-in-the-Loop）全栈工作台**，适用于财务发票（含多行商品明细）、商业合同、候选人简历、跨境物流运单及各类非标行业单据。

区别于市面上常见的对话套壳 Demo，本项目完整打通了企业级落地闭环：

> **自动单据分类路由（Auto-Classify） → 异步 4 步多模态提取（扁平字段 + 多行明细表 Line Items） → 确定性财务勾稽与业务规则校验 → 防遮挡原文坐标高亮联动 → 严格防幻觉 `Ask AI` 视觉溯源问答 → 人工红绿 Diff 校对与审核锁定 → 3 Sheet 专业 Excel / HMAC 签名 Webhook / 开发者 REST API → ROI 与 Prompt 迭代观测看板**

<p align="center">
  <a href="https://docpulse-ai-production.up.railway.app/?lang=zh"><strong>🚀 立即在线体验交互式 Demo（免注册 / 免 API Key · 内置 15 秒引导）</strong></a>
</p>

## 🎬 产品演示视频（83 秒完整端到端流程）

> 一览企业级落地全链路：**原文坐标高亮与多行商品明细 → 实时财务勾稽告警与人工红绿 Diff 纠错 → 防幻觉 `Ask AI` 视觉溯源问答 → 审核锁定、三表 Excel 与签名 ERP Webhook → 多页商业合同跨页定位 → ROI 看板、REST API 与多模型 BYOK**。

https://github.com/user-attachments/assets/ab22b2e7-c5f0-4dd6-a180-df9ebccc2eaa

<p align="center">
  <img src="docs/screenshots/workbench-diff.png" alt="DocPulse AI 左右分屏工作台：原文坐标高亮定位、多行明细表、实时财务勾稽校验与红绿人工 Diff 校对" width="100%" />
</p>

---

## 开箱即用的核心业务场景

| 业务领域 | 自动化处理单据 | 内置可验证亮点 |
| :--- | :--- | :--- |
| **财务报销与 AP 应付自动化** | 增值税发票、欧美 SaaS 商业发票、采购单、收据 | **3 行商品/费用明细表提取**、实时**财务勾稽校验**（`不含税 + 税额 == 价税合计`、`明细行合计 == 不含税额`）、3 Sheet Excel 与签名 ERP Webhook |
| **法务与商业合同审查** | 服务协议、MSA 定制合同、采购合同 | 多页 PDF **跨页自动跳转定位**、合同**生效/交付日期顺序校验**、带严格防幻觉拒答机制的 **Ask AI** 视觉溯源问答 |
| **HR 招聘与简历入库（ATS）** | 非标排版 PDF / 图片候选人简历 | 批量拖拽上传 + **Auto-Classify 自动路由**、标准化人才字段、邮箱格式正则校验、一键批量导出 Excel / CSV / JSON |
| **跨境物流与非标定制单据** | 国际空运单、提单、报关单、医疗理赔单 | 无代码**可视化模板编辑器**（内置一键载入*跨境物流运单*草稿）+ 开发者 **REST API 抽屉**（直连 n8n / Make / Zapier / ERP） |

---

## 核心功能亮点

### 1. 多行明细表（`table` / Line Items）、严格金额解析与异常清单
- **扁平字段 + 嵌套明细表提取**：同时支持表头扁平字段与**多行商品/费用明细表**（`description` / `qty` / `unit_price` / `amount`），工作台右侧支持单元格内联编辑、增删行、Diff 对比，以及**点击任意明细行联动脉冲高亮左侧对应原文行 BBox**。
- **严格金额解析与行级校验兜底**：前后端双端实时校验引擎（`backend/app/services/validator.py` + `frontend/src/lib/validator.ts`）支持 `math_sum`、`table_sum`、`date_order` 与 `regex`，正确解析会计括号负数（`(20.00)`）、美式/中式千分位（`1,234.56`）与欧陆小数（`1.234,56`）。明细行缺失或格式无效（如「待确认」）绝不静默跳过，直接定位到具体行与单元格并区分「金额缺失 / 格式无效 / 合计不一致」。
- **可逐项处理的异常清单**：将勾稽异常、缺失/未识别字段与低置信度项汇总到审核面板顶部，点击 **`定位`** 一键跳转至对应字段或明细单元格并高亮左侧原文。

### 2. 自动单据分类路由（Auto-Classify）与异步 4 步进度流
- **自动识别单据类型并路由模板（`template_id="auto"`）**：混合上传发票、合同、简历时无需人工逐一选择模板；配置真实模型时自动走快速 LLM 分类，零 Key 演示模式下走多语言加权特征打分器，并在批量队列、任务列表和工作台顶部展示 `自动路由` 置信度徽章。
- **异步后台任务流**：新增 `POST /api/documents/upload-async` 与 `GET /api/documents/{id}/status`，避免大文件/多页 PDF 触发网关超时，前端实时呈现 **4 步阶段进度条**（`1. 高清渲染 → 2. 自动分类 → 3. 结构化提取 → 4. 坐标与勾稽`）。

### 3. 左右分屏双向坐标联动与智能防遮挡标签
- 左侧高清多页文档画布（支持 `55%–200%` 缩放、适应宽度、全部框/仅选中切换），右侧动态校对表单。
- **防遮挡标签智能避让**：自动检测上方紧邻的原文框（如垂直紧凑排列的发票金额区），将悬浮标签动态避让至框体右侧或左侧，避免遮挡相邻数字。
- 5 色状态高亮反馈：**蓝色**（高置信度）、**琥珀虚线**（低置信度 `<80%`）、**翠绿色**（已确认）、**紫色**（已人工修订）、**青蓝色**（Ask AI / 明细行视觉溯源）。

### 4. 带视觉 BBox 溯源的文档 AI 问答（Ask AI / Grounded Q&A）
- 工作台内置 **Ask AI** 对话标签页，可一键快捷提问或自由追问税额差异、违约金上限、付款节点与候选人匹配度；点击引用胶囊（如 `[1] P2`）自动跨页跳转并脉冲高亮原文行。
- **严格防幻觉拒答机制**：区分 `依据充分 · N 处溯源` 与 `文档未提及`（绝不编造事实），支持**一键加入审核备注**且在免 Key 演示模式下同样可完整体验。

### 5. 模型无关架构与前端会话级 BYOK（自带密钥）
- **前端临时 BYOK 弹窗**：点击顶部 **「配置临时 BYOK Key」** 即可填入自己的 **OpenAI (`gpt-4o` / `gpt-4o-mini`)**、**Google Gemini (`gemini-3.5-flash-lite`)**、**Anthropic Claude (`claude-3-5-sonnet`)** 或 **自定义 OpenAI 兼容接口** 立即实测自己的真实 PDF/图片；密钥仅存于浏览器 `sessionStorage`，通过 `X-BYOK-*` 请求头逐次透传，服务端绝不落库、不打日志。
- **私有化与合规部署**：通过 `CUSTOM_LLM_BASE_URL` 即插即用接入内网 **Ollama / vLLM** 或 **Azure OpenAI**，确保敏感财务与法务单据数据不出内网。
- **免 Key 商业演示与 15 秒引导**：内置可关闭的 3 步快速指引条，一键生成中英文高仿真 3 行明细发票、2 页商业合同与技术简历 PDF。

### 6. 服务端审核门槛、正式/草稿导出分离与开发者 API 集成
- **服务端审核与锁定门槛**：`PATCH /api/documents/{id}/review` 在批准时按最终字段重跑确定性业务校验，存在阻断异常返回 `422` 拒绝批准；文档批准锁定后禁止直接修改或重置（返回 `409`），必须先执行 `reopen` 解锁。
- **红绿 Diff 与一键交付**：实时展示红底删除线（AI 原值）→ 绿底高亮（人工修正），支持单字段一键还原、快捷键（`Alt+↓` / `Ctrl+Enter` / `Ctrl+S`），批准后在顶部绿色锁定横幅直接提供**「导出已批准 Excel」**主按钮。
- **正式导出与草稿导出分离**：`POST /api/exports/download` 默认仅允许正式导出已批准文档（含未批准草稿返回 `409`），显式传 `allow_draft=true` 时才导出草稿，并在文件名、`X-DocPulse-Export-Scope` 响应头以及 Excel/CSV `Delivery State` 列中明确区分，支持 3 Sheet `.xlsx`（`Extracted_Data` / `Diff_Audit_Trail` / `Line_Items`）、UTF-8 BOM `.csv` 与 `.json`。
- **真实上传禁止回退示例值与假坐标**：真实文件在 `provider="auto"` 且无可用模型时明确报错提示配置模型或 BYOK，绝不静默降级为示例数据；未提取到的字段统一标记为「未识别」（空值、`bbox: null`），避免污染审核结果。
- **开发者 REST API 抽屉 & 生产级 Webhook**：
  - 点击顶部 **`API`** 按钮，按任意模板（含 `auto`）一键复制 `cURL`、`Python`、`Node.js` 及 **HMAC-SHA256 验签** 示例代码，快速对接 ERP / n8n / Make / Zapier。
  - Webhook 推送附带 `X-DocPulse-Timestamp` 与 `X-DocPulse-Signature`（`t=<ts>,v1=<hmac_sha256>`）签名头，支持自定义 Signing Secret、模拟/真实投递、日志审计与**一键重试**。
- **ROI 质量与 Prompt 调优看板**：基于人工 Diff 统计已审核文档的**人工一致率（未修改率）**、预估节省工时、真实 API Token 成本（Demo 不计入费用）、各引擎耗时以及**高频人工纠错字段排行**。

---

## 生产级安全与工程加固

本项目针对公开云端演示与企业内网私有化部署双重场景完成了代码级安全加固：

- **出站 URL SSRF 防护（`backend/app/services/url_security.py`）**：对 Webhook `target_url` 与 `X-BYOK-Base-Url` 执行严格校验——仅允许 `http` / `https`，拒绝内嵌账号密码，拦截 `localhost` / `*.local` / `*.internal` / `metadata.google.internal` 等主机名，并对字面量 IP 与 DNS 解析出的全部 IPv4 / IPv6（含 IPv4-mapped IPv6 如 `::ffff:169.254.169.254`）拦截回环、私网（RFC1918）、AWS/GCP/Azure 元数据（`169.254.169.254`）与 CGNAT/阿里云元数据（`100.64.0.0/10`、`100.100.100.200`）。真实 Webhook 请求强制 `follow_redirects=False` 防止 302 重定向绕过。
- **会话级 BYOK 零落库**：访客临时填入的模型 Key 仅保存在当前标签页 `sessionStorage`，经请求头透传，服务端不持久化、不落日志。
- **Webhook HMAC-SHA256 签名与重试密钥防泄露**：按 `"{timestamp}.{raw_body}"` 计算签名；重试接口（`POST /api/exports/webhook/{log_id}/retry`）仅通过 JSON 请求体或 `X-DocPulse-Signing-Secret` 请求头接收密钥，绝不经 URL Query 传递，防止密钥落入代理/网关访问日志。
- **私有化内网开关**：公开云端默认 `ALLOW_PRIVATE_NETWORK_URLS=false`；企业隔离内网对接本地 Ollama 或内网 ERP 时，可在 `backend/.env` 中显式设为 `true`。

---

## 界面预览（英文商业演示模式）

### 带视觉 BBox 溯源的文档 AI 问答（Ask AI）

<p align="center">
  <img src="docs/screenshots/ask-ai-citations.png" alt="DocPulse AI Ask AI 文档问答：严格防幻觉依据徽章、可点击跨页引用胶囊与第 2 页青蓝色 BBox 原文高亮定位" width="100%" />
</p>

### 跨页坐标定位与人工 Diff 审核闭环

<p align="center">
  <img src="docs/screenshots/contract-audit.png" alt="2页英文商业合同跨页自动定位、Diff 变更审计与审核入库锁定" width="100%" />
</p>

| 15 秒引导、自动分类路由与批量任务中心 | 待处理异常清单与服务端批准门槛 |
| :---: | :---: |
| ![首页、自动分类与快速引导](docs/screenshots/intake-home.png) | ![待处理异常清单与批准门槛](docs/screenshots/validation-alert.png) |

| HMAC-SHA256 签名 ERP Webhook 推送与重试 | 开发者 REST API 接入抽屉（cURL / Python / Node） |
| :---: | :---: |
| ![HMAC 签名 Webhook 集成推送](docs/screenshots/webhook-push.png) | ![开发者 REST API 接入抽屉](docs/screenshots/api-integration.png) |

| 可视化自定义 Schema 模板编辑器 | ROI 质量、成本与 Prompt 迭代洞察看板 |
| :---: | :---: |
| ![自定义模板编辑器](docs/screenshots/templates-editor.png) | ![ROI 数据观测看板](docs/screenshots/roi-analytics.png) |

---

## 系统架构

```mermaid
flowchart LR
    A["PDF / 图片上传<br/>(批量队列 · 手机拍照 · 异步任务)"] --> B["pypdfium2 高清渲染<br/>与字符级文本解析"]
    B --> CL["Auto-Classify 自动分类<br/>(LLM 或双语启发式路由)"]
    CL --> C{"模型无关路由引擎<br/>(会话 BYOK → 服务端 Env → Demo)"}
    C -->|"多模态视觉"| D["OpenAI · Gemini · Claude<br/>(扁平字段 + 多行明细表 + 2D BBox)"]
    C -->|"私有化 / 兼容接口"| E["Ollama · vLLM · Azure<br/>(SSRF 安全校验)"]
    C -->|"零 Key 演示"| F["中英双语商业样本引擎<br/>(3 行明细发票 · 2 页合同 · 简历)"]
    D & E & F --> V["确定性业务规则校验引擎<br/>(财务勾稽 · 明细汇总 · 日期 · 正则)"]
    V --> G["左右分屏校对工作台<br/>(防遮挡 BBox + 可编辑明细表)"]
    G --> Q["Ask AI 视觉溯源问答<br/>(严格防幻觉 + 跨页点击高亮)"]
    G --> H["人工 Diff 校对与审核锁定<br/>(实时红绿勾稽反馈)"]
    H --> I["3 Sheet Excel / CSV / JSON<br/>与 HMAC 签名 Webhook (SSRF 防护)"]
    H --> J["ROI 准确率与 Prompt<br/>调优观测看板"]
```

---

## 核心 REST API 接口速查

启动服务后可在 **`/docs`** 查看完整交互式 Swagger 文档。

| 接口方法与路径 | 功能说明 |
| :--- | :--- |
| `GET /api/health` | 服务健康状态与服务端模型可用性检查 |
| `POST /api/documents/upload` | 同步上传、Auto-Classify（`template_id=auto`）、提取与业务校验 |
| `POST /api/documents/upload-async` | 异步上传（立即返回 `202 Accepted` 与 `document_id`） |
| `GET /api/documents/{id}/status` | 查询异步任务 4 步实时进度（`rendering` → `classifying` → `extracting` → `validating` → `completed`） |
| `POST /api/documents/demo/{sample_key}` | 一键生成并提取中英文内置商业样本（`invoice` / `contract` / `resume`） |
| `PATCH /api/documents/{id}/review` | 提交人工修订（兼容扁平字段与 `table` 明细行）、重算 Diff/人工一致率并流转审核状态 |
| `POST /api/documents/{id}/ask` | 单文档多轮带 BBox 溯源 AI 问答（支持会话 BYOK 透传） |
| `GET/POST/PUT/DELETE /api/templates` | 自定义提取模板 Schema 与校验规则管理 |
| `POST /api/exports/download` | 单份/批量导出 3 Sheet `.xlsx`（`Extracted_Data` + `Diff_Audit_Trail` + `Line_Items`）、`.csv`、`.json` |
| `POST /api/exports/webhook` | 推送带 HMAC-SHA256 签名的标准 JSON 至模拟端点或经 SSRF 校验的 HTTP(S) 地址 |
| `POST /api/exports/webhook/{log_id}/retry` | 一键重试历史 Webhook 投递（密钥经 JSON Body 或 `X-DocPulse-Signing-Secret` 请求头安全传递） |
| `GET /api/analytics/overview` | ROI 指标汇总、已审核文档人工一致率、真实 API 耗时/Token（不含 Demo）与高频纠错字段 |

---

## 快速启动

### 方式一：Docker 一键私有化部署（推荐生产交付）

```bash
# 1. 可选：配置 BYOK 模型 Key（留空即可直接运行零 Key 演示模式）
cp backend/.env.example backend/.env

# 在 backend/.env 设置 DOCPULSE_USERS 后再启动，详见下文
# 2. 单容器构建并启动（FastAPI 自动托管前端构建产物）
docker compose up -d --build
```

Docker 和生产环境要求配置账号。运行 `python -c "import secrets; print(secrets.token_urlsafe(32))"` 为每个用户分别生成随机口令。在 `backend/.env` 添加 `DOCPULSE_USERS={"alice":"替换为第一组随机口令","bob":"替换为第二组随机口令"}`。账号仅用小写字母、数字、下划线和短横线，口令至少 24 个 ASCII 字符。浏览器弹出登录框时输入账号和对应口令。网络部署需要 HTTPS，反向代理应保留 Host 和协议。更改账号后重建容器。不要提交 .env。

每个账号独立使用 storage/account_账号.db，文件与页面保存在同一存储卷，备份时请保存整个卷。不要将旧账号名分配给其他人。未配置账号的本机开发或桌面模式继续使用原数据库。已有文档不会自动迁移。启用账号后请使用后端托管的同源前端。

启动后访问：
- 中文版：`http://localhost:8000/?lang=zh`
- 英文版：`http://localhost:8000/?lang=en`

### 方式二：本地开发启动

**环境要求**：Python 3.11+、Node.js 20+。

```bash
# 后端
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

```bash
# 前端（新开终端）
cd frontend
npm install
npm run dev
```

- 前端页面：`http://localhost:5173`
- 后端 Swagger 文档：`http://127.0.0.1:8000/docs`
- Windows 下也可直接双击根目录 `start-dev.bat` 一键同时启动前后端。

---

## 环境变量说明（`backend/.env`）

| 变量名 | 默认值 | 说明 |
| :--- | :--- | :--- |
| `OPENAI_API_KEY` | `""` | OpenAI API Key（多模态视觉提取 `gpt-4o` / `gpt-4o-mini`） |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | OpenAI API 基础地址 |
| `OPENAI_MODEL` | `gpt-4o-mini` | OpenAI 视觉模型 ID |
| `GEMINI_API_KEY` | `""` | Google Gemini API Key（多模态 PDF/图片解析与 2D BBox 定位） |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Gemini 模型 ID |
| `ANTHROPIC_API_KEY` | `""` | Anthropic Claude API Key（复杂长合同与高精度视觉提取） |
| `ANTHROPIC_BASE_URL` | `https://api.anthropic.com` | Anthropic API 基础地址 |
| `ANTHROPIC_MODEL` | `claude-3-5-sonnet-latest` | Claude 模型 ID |
| `CUSTOM_LLM_BASE_URL` | `""` | 私有化部署（Ollama / vLLM / Azure）或 OpenAI 兼容接口地址 |
| `CUSTOM_LLM_API_KEY` | `""` | 自定义接口密钥（本地 Ollama 可留空） |
| `CUSTOM_LLM_MODEL` | `""` | 自定义接口模型 ID |
| `ENABLE_DEMO_MODE` | `true` | 开启零 Key 中英文商业样本演示模式 |
| `DOCPULSE_USERS` | `{}` | HTTP Basic 账号凭据 JSON 映射（如 `{"alice":"24位以上随机口令"}`）；Docker/网络部署必填，每个账号独立 SQLite 库与文件目录 |
| `DOCPULSE_PUBLIC_DEMO` | `false` | 显式开启公开免登隔离演示模式（仅在 `DOCPULSE_USERS` 为空时生效） |
| `DOCPULSE_PUBLIC_DEMO_ORIGIN` | `""` | 可选：公开演示写操作允许的 `Origin`（逗号分隔）；留空默认仅允许同源请求 |
| `ALLOW_PRIVATE_NETWORK_URLS` | `false` | 出站 SSRF 防护开关；公开云端保持 `false`，仅隔离内网对接本地 Ollama/ERP 时设为 `true` |

---

## 自动化测试验收

每次推送 `main` 与每个 Pull Request 都会运行 [`.github/workflows/ci.yml`](./.github/workflows/ci.yml)：

| 任务 | 验证内容 |
| :--- | :--- |
| **后端** | `ruff` 运行时致命错误门禁 → `pytest`（112 个用例）→ 再用 `tests/run_all.py` 跑一遍，证明套件不依赖 pytest |
| **前端** | `oxlint` → `vitest`（24 个用例）→ `tsc -b` + `vite build` 生产构建 |

本地运行：

```bash
# 后端 — 推荐 pytest
cd backend
python -m pip install -r requirements.txt -r requirements-dev.txt
python -m pytest tests -q

# 后端 — 无需 pytest（离线 / 受限网络环境）
cd backend
python tests/run_all.py                          # 全部用例
python tests/run_all.py test_health test_exports  # 只跑指定模块
```

```bash
# 前端
cd frontend
npm ci
npm test          # vitest
npm run build     # tsc -b && vite build
```

测试与开发数据完全隔离：`tests/support.py` 把 `DATABASE_URL` 指向
`backend/storage/test_docpulse.db`，启动前删除旧文件，每个用例结束时自动清理自己创建的
文档（含渲染出的页面图片）。

覆盖范围：模板管理、中英文 PDF 渲染与坐标精修、3 行 Line Items 提取与 3 Sheet Excel 导出、
财务勾稽校验红绿切换、Auto-Classify 路由、异步任务分步进度、Ask AI 防幻觉溯源、
HMAC-SHA256 Webhook 签名与重试（仅 Body / Header，绝不走 URL Query），以及 9 类内网/云元数据
SSRF 目标在 Webhook 与 BYOK Base URL 两条链路上的拦截。

---

## 项目目录结构

```text
docpulse-ai/
├── backend/
│   ├── app/
│   │   ├── api/                 # health, templates, documents (同步/异步/问答/校对), exports, analytics
│   │   ├── services/
│   │   │   ├── pdf_parser.py    # pypdfium2 高清逐页渲染与字符级 BBox 坐标精修（扫描件走视觉模型，定位依赖文本层）
│   │   │   ├── classifier.py    # 自动单据分类与模板路由（LLM + 双语启发式）
│   │   │   ├── extractor.py     # 模型无关提取引擎（OpenAI/Gemini/Claude/Custom/Demo + 明细表）
│   │   │   ├── validator.py     # 确定性业务规则校验引擎（math_sum/table_sum/date_order/regex）
│   │   │   ├── document_qa.py   # 带可点击视觉溯源的文档 AI 问答引擎
│   │   │   ├── runtime_byok.py  # 零落库会话级 BYOK 请求头解析器
│   │   │   ├── url_security.py  # 出站 URL SSRF 防护校验器（IPv4/IPv6/DNS/云元数据拦截）
│   │   │   └── demo_samples.py  # 基于 ReportLab 的中英文高仿真商业样本 PDF 生成器（3 行明细发票/双页合同/简历）
│   │   ├── database.py          # SQLAlchemy 会话与 SQLite 幂等列迁移
│   │   ├── models.py            # ORM 数据模型（Template, Document, Extraction, WebhookLog）
│   │   ├── schemas.py           # Pydantic v2 请求响应契约
│   │   ├── seed.py              # 内置商业模板与业务校验规则初始化
│   │   └── main.py              # FastAPI 入口与单容器前端 SPA 托管
│   └── tests/                   # pytest 套件（112 个用例）+ 零依赖 run_all.py 运行器
├── frontend/
│   └── src/
│       ├── components/          # Header, IntakeView, WorkbenchView, DocumentCanvas, DocumentAskPanel,
│       │                        # TemplatesView, AnalyticsView, WebhookModal, ByokModal, ApiIntegrationModal
│       ├── i18n/                # 完整中英双语词典与字段名本地化
│       ├── lib/                 # api.ts, byok.ts (sessionStorage), validator.ts (前端实时勾稽引擎)
│       └── types/               # 完整 TypeScript 类型契约
├── Dockerfile                   # 多阶段单容器生产镜像构建
├── docker-compose.yml           # 一键私有化部署编排
└── start-dev.bat                # Windows 一键开发启动脚本
```

---

## 适用范围与已知限制

企业评估前请先读这一节。DocPulse AI 的定位是 **self-hosted、单租户（single-tenant）工作台**：
在"文档处理"真正关键的环节（坐标溯源、确定性校验、Diff 审计、HMAC 签名 Webhook、SSRF 防护）
是生产级实现，而下列能力**明确不在当前范围内**。这些是边界，不是隐藏缺陷：

- **仅提供轻量内置 HTTP Basic 账号隔离（无 OAuth / SSO / RBAC）。** Docker 与网络部署通过
  `DOCPULSE_USERS` 强制校验 HTTP Basic 凭据，并为每个账号隔离独立 SQLite 库与文件目录；
  但不包含 OIDC/SAML 单点登录、自助注册或细粒度角色权限，企业 IdP 集成请在前方叠加认证网关或反向代理。
- **默认使用 SQLite。** `DATABASE_URL` 可以指向 PostgreSQL，但建表与迁移脚本只在 SQLite 上验证过。
- **异步任务调度是进程内的。** `/upload-async` 基于 FastAPI `BackgroundTasks` 执行后台解析
  （阶段与进度 `job_stage` / `job_progress` 已持久化到数据库以支持多 worker / 重启查询，
  但任务执行本身若在中途遭遇进程重启不会自动断点续跑）；横向扩容前建议接入 Redis / Celery / RQ 等独立任务队列。
- **扫描件没有 OCR 兜底。** 纯图片页依赖多模态模型的视觉能力，没有 Tesseract / PaddleOCR 链路。
- **文件存储在本机磁盘**（`backend/storage`），因此容器不是无状态的。
- **BYOK 意味着模型由你提供。** 不含内置推理；未配置任何 Key 时应用停留在确定性的演示模式。

---

## 企业定制与联系

如需针对特定行业单据（财务发票/采购订单、报关单、医疗理赔单、ERP/SAP/飞书/钉钉/n8n/Zapier 对接或私有化 VPC 部署）进行定制开发，欢迎联系：

- **个人站**：[www.chengxiaoming.dev](https://www.chengxiaoming.dev)
- **邮箱**：[contact@chengxiaoming.dev](mailto:contact@chengxiaoming.dev)
