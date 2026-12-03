# DocPulse AI — 智能文档提取与人工校对工作台

[![English](https://img.shields.io/badge/Language-English-indigo.svg)](./README.md)
[![简体中文](https://img.shields.io/badge/语言-简体中文-blue.svg)](./README_ZH.md)
![React 19](https://img.shields.io/badge/前端-React%2019%20%2B%20TypeScript%20%2B%20Tailwind%20v4-38bdf8)
![FastAPI](https://img.shields.io/badge/后端-Python%20FastAPI%20%2B%20PyMuPDF-10b981)
![AI 引擎](https://img.shields.io/badge/AI-模型无关%20BYOK%20(OpenAI%20%C2%B7%20Gemini%20%C2%B7%20Claude%20%C2%B7%20私有化)-8b5cf6)
![Docker](https://img.shields.io/badge/部署-单容器一键私有化部署-2496ed)

**DocPulse AI** 是一套面向企业真实生产场景的 **AI 智能文档提取（IDP）与人工校对（Human-in-the-Loop）全栈工作台**，适用于财务发票、商业合同、候选人简历、跨境物流运单及各类非标行业单据。

区别于市面上常见的对话套壳 Demo，本项目完整打通了企业级落地闭环：**自动单据分类路由（Auto-Classify） → 异步分步多模态提取（扁平字段 + 多行明细表 Line Items） → 确定性财务勾稽与业务规则校验 → 原文坐标高亮定位 → 带视觉 BBox 溯源的文档 AI 问答（Ask AI） → 人工红绿 Diff 校对与审核锁定 → 3 Sheet 专业 Excel / HMAC 签名 Webhook 推送 / 开发者 REST API → ROI 与准确率观测看板**。

<p align="center">
  <a href="https://docpulse.chengxiaoming.dev/?lang=zh"><strong>🚀 立即在线体验交互式 Demo（免注册 / 免 API Key）</strong></a>
</p>

<p align="center">
  <img src="docs/screenshots/workbench-diff.png" alt="DocPulse AI 左右分屏工作台：原文坐标高亮定位与实时红绿人工 Diff 校对" width="100%" />
</p>

---

## 核心功能亮点

1. **多行明细表（Line Items）提取与确定性财务勾稽校验**
   - 支持扁平字段与**多行 `table` 商品/费用明细表**提取（如发票品名、数量、单价、金额），工作台右侧支持内联编辑、增删行及**点击任意明细行高亮左侧对应原文行 BBox**。
   - 内置**确定性业务规则校验引擎**（`math_sum` 价税合计勾稽、`table_sum` 明细行汇总校验、`date_order` 合同日期逻辑、`regex` 格式校验）：账目偏差实时标红并标出差额，人工修正后无需保存即可毫秒级变绿通过。
2. **自动识别单据类型路由（Auto-Classify）与异步分步进度流**
   - 上传区默认提供 **「✨ 自动识别单据类型并路由模板」**，混合丢入发票、合同、简历也能自动识别并匹配对应 Schema，并展示路由置信度徽章。
   - 支持异步后台任务（`/api/documents/upload-async` + `/status`）与前端 **4 步实时阶段进度条**（`1. 高清渲染 → 2. 自动分类 → 3. 结构化提取 → 4. 坐标精修与勾稽校验`）。
3. **左右分屏 + 双向原文坐标联动与智能防遮挡标签**
   - 左侧高清多页文档画布（支持 `55%–200%` 缩放、适应宽度、全部框/单框切换、标签智能避让不遮挡相邻数字），右侧结构化动态表单。
   - 点击右侧字段或明细行 → 左侧**自动跨页跳转、居中并脉冲高亮**对应原文；点击左侧任意彩色定位框 → 右侧自动聚焦对应输入框。
4. **带视觉 BBox 溯源的文档 AI 问答（Ask AI / Grounded Q&A）**
   - 工作台右侧内置 **Ask AI** 对话标签页，支持一键快捷提问与自由追问税额差异、违约风险、付款条款与候选人匹配度；点击回答中的溯源胶囊（如 `[1] P2`）即可自动跨页跳转并脉冲高亮原文对应行。
   - 内置**严格防幻觉拒答机制**（文档未提及则明确标注拒答，不编造事实）、**一键加入审核备注**闭环联动，且在免 API Key 演示模式下同样可完整交互体验。
5. **模型无关（Model-Agnostic）与前端临时 BYOK 密钥透传**
   - **前端会话级 BYOK**：点击顶部 **「配置临时 BYOK Key」** 弹窗即可填入自己的 OpenAI / Gemini / Claude / 私有化接口 Key 立即测试真实单据；密钥仅存浏览器 `sessionStorage` 并通过请求头透传，服务端绝不落库。
   - **私有化与 OpenAI 兼容接口**：通过 `CUSTOM_LLM_BASE_URL` 即插即用接入本地 **Ollama / vLLM**（数据不出内网，满足 GDPR/合规要求）、**Azure OpenAI** 或其他兼容引擎。
   - **内置双语商业样本引擎**：免 API Key 即可一键生成高仿真中英文 3 行明细发票、2 页商业合同与简历 PDF，配 15 秒交互式快速指引条，随时用于客户演示。
6. **人工 Diff 校对闭环与高频效率快捷键**
   - 修改任意字段实时展示红底删除线（AI 原值）→ 绿底高亮（人工修正），支持单字段一键还原、审核备注、独立 **Diff 审计** 视图。
   - 支持高频快捷键：`Alt+↓` 跳到下一个待复核字段、`Ctrl+Enter` 确认并跳转、`Ctrl+S` 保存草稿。
7. **开发者 REST API 抽屉、3 Sheet Excel 导出与 HMAC 签名 Webhook**
   - 顶部内置 **`API`** 接入抽屉，一键生成当前模板的 `cURL`、`Python`、`Node.js` 及 Webhook 验签代码，便于快速对接 ERP / n8n / Make / Zapier。
   - 支持批量拖拽与手机拍照采集，批量导出 **3 Sheet 专业 Excel (`.xlsx`：结构化主表 + 人工 Diff 审计表 + `Line_Items` 明细表)**、防乱码 **CSV**、**JSON**。
   - 内置生产级 Webhook 推送控制台，支持 **HMAC-SHA256 签名请求头（`X-DocPulse-Signature`）**、自定义 Signing Secret、模拟/真实推送、日志审计与**失败一键重试**。
8. **可视化自定义模板编辑器、ROI 观测看板与完整中英双语切换**
   - 无需改代码即可新建/克隆行业单据 Schema；基于人工 Diff 真实反推 **AI 首次准确率**、节省工时与高频纠错字段；顶部一键切换 `中文 / EN`（支持 `?lang=en` / `?lang=zh`）。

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

| 上传工作台、一键商业样本与批量导出 | ERP Webhook 推送与回执日志 |
| :---: | :---: |
| ![首页与批量导出](docs/screenshots/intake-home.png) | ![Webhook 集成推送](docs/screenshots/webhook-push.png) |

| 可视化自定义 Schema 模板编辑器 | ROI 质量、成本与 Prompt 迭代洞察看板 |
| :---: | :---: |
| ![自定义模板编辑器](docs/screenshots/templates-editor.png) | ![ROI 数据观测看板](docs/screenshots/roi-analytics.png) |

---

## 快速启动

### 方式一：Docker 一键私有化部署（推荐交付客户使用）

```bash
# 1. 可选：按需配置你的 BYOK 模型 Key（OpenAI / Gemini / Claude / 私有化接口，不配也可跑内置演示模式）
cp backend/.env.example backend/.env

# 2. 单容器构建并启动（FastAPI 自动托管前端构建产物）
docker compose up -d --build
```

启动后访问：
- 中文版：`http://localhost:8000/?lang=zh`
- 英文版：`http://localhost:8000/?lang=en`

### 方式二：Windows / 本地开发启动

1. 复制 `backend/.env.example` 为 `backend/.env`，按需填入 `OPENAI_API_KEY` / `GEMINI_API_KEY` / `ANTHROPIC_API_KEY` 或私有化 `CUSTOM_LLM_*` 配置。
2. Windows 下直接双击根目录 `start-dev.bat` 即可同时启动前后端：
   - 前端页面：`http://localhost:5173`
   - 后端 Swagger 文档：`http://127.0.0.1:8000/docs`

---

## 自动化测试验收

```bash
cd backend
# Windows PowerShell
$env:PYTHONPATH="."
.\.venv\Scripts\python.exe tests\test_phase0.py
.\.venv\Scripts\python.exe tests\test_phase1.py
.\.venv\Scripts\python.exe tests\test_phase3.py
.\.venv\Scripts\python.exe tests\test_phase4.py
.\.venv\Scripts\python.exe tests\test_phase5.py
.\.venv\Scripts\python.exe tests\test_phase6_qa.py
.\.venv\Scripts\python.exe tests\test_phase7_pro_features.py
```

---

## 企业定制与联系

如需针对特定行业单据（报关单、医疗理赔单、采购订单、ERP/飞书/钉钉对接或私有化部署）进行定制开发，欢迎联系：

- **Upwork**：[在 Upwork 上联系我](https://www.upwork.com/freelancers/~01e79ad52fe73d607e)
