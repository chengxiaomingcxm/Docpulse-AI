# DocPulse AI — 智能文档提取与人工校对工作台

[![English](https://img.shields.io/badge/Language-English-indigo.svg)](./README.md)
[![简体中文](https://img.shields.io/badge/语言-简体中文-blue.svg)](./README_ZH.md)
![React 19](https://img.shields.io/badge/前端-React%2019%20%2B%20TypeScript%20%2B%20Tailwind%20v4-38bdf8)
![FastAPI](https://img.shields.io/badge/后端-Python%20FastAPI%20%2B%20PyMuPDF-10b981)
![AI 引擎](https://img.shields.io/badge/AI-模型无关%20BYOK%20(OpenAI%20%C2%B7%20Gemini%20%C2%B7%20Claude%20%C2%B7%20私有化)-8b5cf6)
![Docker](https://img.shields.io/badge/部署-单容器一键私有化部署-2496ed)

**DocPulse AI** 是一套面向企业真实生产场景的 **AI 智能文档提取（IDP）与人工校对（Human-in-the-Loop）全栈工作台**，适用于财务发票、商业合同、候选人简历、跨境物流运单及各类非标行业单据。

区别于市面上常见的对话套壳 Demo，本项目完整打通了企业级落地闭环：**多模态结构化提取 → 原文坐标高亮定位 → 带视觉 BBox 溯源的文档 AI 问答（Ask AI） → 人工红绿 Diff 校对与审核锁定 → 双 Sheet 专业 Excel / CSV / ERP Webhook 推送 → ROI 与准确率观测看板**。

<p align="center">
  <a href="https://docpulse.chengxiaoming.dev/?lang=zh"><strong>🚀 立即在线体验交互式 Demo（免注册 / 免 API Key）</strong></a>
</p>

<p align="center">
  <img src="docs/screenshots/workbench-diff.png" alt="DocPulse AI 左右分屏工作台：原文坐标高亮定位与实时红绿人工 Diff 校对" width="100%" />
</p>

---

## 核心功能亮点

1. **左右分屏 + 双向原文坐标联动（BBox Grounding）**
   - 左侧高清多页文档画布（支持 `55%–200%` 缩放、适应宽度、全部框/单框切换），右侧结构化动态表单。
   - 点击右侧字段 → 左侧**自动跨页跳转、居中并脉冲高亮**对应原文；点击左侧任意彩色定位框 → 右侧自动聚焦对应输入框。
   - 高亮框随校对状态实时变色：**蓝色**（高置信度）、**琥珀虚线**（低置信度预警）、**翠绿色**（已确认）、**紫色**（已人工修订）、**青蓝色**（Ask AI 视觉溯源）。
2. **带视觉 BBox 溯源的文档 AI 问答（Ask AI / Grounded Q&A）**
   - 工作台右侧内置 **Ask AI** 对话标签页，支持一键快捷提问与自由追问税额差异、违约风险、付款条款与候选人匹配度；点击回答中的溯源胶囊（如 `[1] P2`）即可自动跨页跳转并脉冲高亮原文对应行。
   - 内置**严格防幻觉拒答机制**（文档未提及则明确标注拒答，不编造事实）、**一键加入审核备注**闭环联动，且在免 API Key 演示模式下同样可完整交互体验。
3. **模型无关（Model-Agnostic / BYOK）多引擎路由**
   - **主流多模态视觉引擎（BYOK）**：原生支持 **OpenAI (`gpt-4o`)**、**Google Gemini (`gemini-2.5-flash`)** 与 **Anthropic Claude (`claude-3-5-sonnet`)**，支持 PDF/图片多模态解析与 2D 边界框定位，电子 PDF 自动叠加 PyMuPDF 字符级坐标精修。
   - **私有化与 OpenAI 兼容接口**：通过 `CUSTOM_LLM_BASE_URL` 即插即用接入本地 **Ollama / vLLM**（数据不出内网，满足 GDPR/合规要求）、**Azure OpenAI**，或可选低成本兼容引擎（如 DeepSeek）。
   - **内置双语商业样本引擎**：免 API Key 即可一键生成高仿真中英文发票、2 页商业合同与简历 PDF，随时用于客户演示。
3. **人工 Diff 校对闭环与高频效率快捷键**
   - 修改任意字段实时展示红底删除线（AI 原值）→ 绿底高亮（人工修正），支持单字段一键还原、审核备注、独立 **Diff 审计** 视图。
   - 支持高频快捷键：`Alt+↓` 跳到下一个待复核字段、`Ctrl+Enter` 确认并跳转、`Ctrl+S` 保存草稿。
4. **可视化自定义模板编辑器**
   - 无需改代码即可新建、克隆、编辑任意行业单据 Schema，内置 **「一键载入行业草稿：跨境物流运单」** 快捷模板。
5. **批量队列、双 Sheet Excel 导出与 Webhook 企业集成**
   - 支持一次拖拽多份文件批量解析、手机浏览器直接拍照采集上传、任务列表批量勾选导出 **Excel (`.xlsx`，含结构化明细表 + 人工 Diff 审计表)**、防乱码 **CSV**、**JSON**。
   - 内置 Webhook 推送弹窗，支持标准 JSON 预览、模拟 ERP 推送与真实 HTTP POST 对接及推送日志记录。
6. **ROI 质量与成本观测看板**
   - 基于人工 Diff 真实反推 **AI 首次字段准确率**、预估节省人工工时、Token 成本与耗时，并自动聚合 **高频人工纠错字段** 指导团队迭代 Prompt。
7. **完整中英双语切换**
   - 顶部一键切换 `中文 / EN`，支持通过 `?lang=en` 链接直接向海外客户展示纯英文版与英文商业样本。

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
```

---

## 企业定制与联系

如需针对特定行业单据（报关单、医疗理赔单、采购订单、ERP/飞书/钉钉对接或私有化部署）进行定制开发，欢迎联系：

- **Upwork**：[在 Upwork 上联系我](https://www.upwork.com/freelancers/~01e79ad52fe73d607e)
