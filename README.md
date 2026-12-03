# DocPulse AI — Intelligent Document Extraction & Human-in-the-Loop Review Workbench

[![English](https://img.shields.io/badge/Language-English-indigo.svg)](./README.md)
[![简体中文](https://img.shields.io/badge/语言-简体中文-blue.svg)](./README_ZH.md)
![React 19](https://img.shields.io/badge/Frontend-React%2019%20%2B%20TypeScript%20%2B%20Tailwind%20v4-38bdf8)
![FastAPI](https://img.shields.io/badge/Backend-Python%20FastAPI%20%2B%20PyMuPDF-10b981)
![AI Engines](https://img.shields.io/badge/AI-Model--Agnostic%20%7C%20BYOK%20(OpenAI%20%C2%B7%20Gemini%20%C2%B7%20Claude%20%C2%B7%20Local)-8b5cf6)
![Docker](https://img.shields.io/badge/Deploy-Single%20Container%20Docker-2496ed)

**DocPulse AI** is a production-ready **Intelligent Document Processing (IDP)** and **Human-in-the-Loop (HITL)** verification platform built for real-world business workflows — invoices, commercial contracts, resumes, freight waybills, and custom industry documents.

Unlike basic LLM chat wrappers, DocPulse AI closes the full enterprise loop: **Auto-Classify Document Routing → Async Step-by-Step Multimodal Extraction (Flat Fields + Multi-Row Line Items) → Deterministic Financial Math & Business Rule Validation → Visual Bounding-Box Grounding → Grounded Document Q&A (`Ask AI`) → Inline Human Diff Verification → 3-Sheet Excel / Signed Webhook ERP Ingestion → ROI & Accuracy Analytics**.

<p align="center">
  <a href="https://docpulse.chengxiaoming.dev/?lang=en"><strong>🚀 Try Interactive Live Demo (No Sign-Up / Zero-Key)</strong></a>
</p>

<p align="center">
  <img src="docs/screenshots/workbench-diff.png" alt="DocPulse AI split-screen workbench showing English commercial invoice visual bounding-box grounding and real-time inline red/green human Diff verification" width="100%" />
</p>

---

## Key Highlights

- **Multi-Row Line Items Extraction & Deterministic Business Validation**
  - Extracts both flat header fields and **multi-row `table` line items** (e.g., invoice SKU / qty / unit price / amount) with inline row editing, add/delete rows, and **row-level BBox highlighting** on the source document.
  - Built-in **Deterministic Validation Engine** (`math_sum`, `table_sum`, `date_order`, `regex`): instantly flags invoice math discrepancies (e.g., `Subtotal + Tax ≠ Total`, showing exact delta) and flips green in real time the moment a reviewer corrects the field.
- **Auto-Classify & Template Routing + Async Step-by-Step Progress**
  - Drop mixed documents (invoices, contracts, resumes) with **`✨ Auto-Classify & Route`** enabled — automatically classifies each document and routes it to the best schema template with confidence badges.
  - Background async processing (`/api/documents/upload-async` + `/status`) with live 4-step progress feedback (`Render Pages → Auto-Classify → AI Extract → BBox & Math Check`).
- **Visual Source Grounding (Bidirectional BBox Sync & Smart Label Avoidance)**
  - Side-by-side split workbench: interactive multi-page PDF/image canvas on the left (`55%–200%` zoom, fit-width) and structured schema form on the right, with collision-aware BBox labels that never obscure adjacent numbers.
  - Click any extracted field or line item → automatically jumps across pages, scrolls, and pulses the exact source region on the document. Click any bounding box → focuses the corresponding input field.
- **Grounded Document Q&A (`Ask AI` with Clickable Visual Citations)**
  - Built-in chat assistant tab right inside the workbench to ask natural-language questions (*"Is there any tax calculation discrepancy?"*, *"What is the liquidated damages cap & governing law?"*) with **clickable citation pills (`[1] P2`)** that jump across pages and pulse-highlight the exact line on the PDF.
  - **Strict Anti-Hallucination Abstention**: clearly labels answers as `Grounded · N source(s)` or `Not in document` when supporting evidence is absent, plus 1-click **Add to Reviewer Notes** integration and zero-key Demo support.
- **Model-Agnostic / Session BYOK AI Routing (Enterprise & GDPR-Friendly)**
  - **In-Browser Session BYOK**: Visitors can click **`Set BYOK Key`** in the header to test their own real PDFs/images with OpenAI, Gemini, Claude, or Custom endpoints — keys stay strictly in `sessionStorage` and are sent via per-request headers with zero server-side persistence.
  - **Self-Hosted & OpenAI-Compatible Endpoints**: Drop-in support for private **Ollama / vLLM** deployments (zero external data egress for strict GDPR/HIPAA compliance), **Azure OpenAI**, or optional low-cost OpenAI-compatible engines via `CUSTOM_LLM_BASE_URL`.
  - **Zero-Friction Demo Mode**: Auto-generates realistic English & Chinese commercial PDFs (3-row SaaS Invoice, 2-page MSA Contract, Tech Resume) with intentional low-confidence & math-mismatch flags so clients can test the full workflow in 15 seconds without API keys.
- **Human-in-the-Loop Diff Audit & Power-User Shortcuts**
  - Live inline red/green Diff comparison (`AI Original` → `Human Fix`), single-field one-click revert, verification checkboxes, and dedicated **Diff Audit** view.
  - Keyboard shortcuts (`Alt+↓` Next Flagged, `Ctrl+Enter` Confirm & Next, `Ctrl+S` Save Draft) and full status lifecycle (`In Review` → `Approved & Locked` / `Rejected` / `Unlock`).
- **Custom Schema Template Builder**
  - Visual no-code schema editor to create, clone, and manage custom extraction templates for any vertical (includes a 1-click *International Air Waybill / Logistics* starter draft).
- **Developer REST API Drawer, 3-Sheet Excel Export & Signed ERP Webhooks**
  - Built-in **`API`** integration modal generating ready-to-copy `cURL`, `Python`, `Node.js`, and HMAC verification snippets for ERP / n8n / Make / Zapier workflows.
  - Multi-select batch export to **3-sheet styled Excel (`.xlsx`: `Extracted_Data` + `Diff_Audit_Trail` + `Line_Items`)**, **UTF-8 BOM CSV**, and **JSON**.
  - Production-grade Webhook console with **HMAC-SHA256 signing (`X-DocPulse-Signature`)**, custom signing secret, payload preview, simulated/live HTTP POST, delivery logs, and **1-click retry**.
- **ROI & Prompt Tuning Analytics Dashboard**
  - Tracks first-pass AI field accuracy (derived from human Diffs), estimated labor time saved, token cost, latency by model, and **Most Frequently Corrected Fields** to guide prompt iteration.
- **Full English / Chinese Bilingual Support (`?lang=en` / `?lang=zh`)**
  - Instant UI & commercial sample PDF switching for both international and Chinese enterprise clients.

---

## Grounded Document Q&A (`Ask AI` with Clickable Visual Citations)

<p align="center">
  <img src="docs/screenshots/ask-ai-citations.png" alt="DocPulse AI Ask AI grounded document Q&A tab with strict grounding badge, clickable cross-page citations, and cyan visual BBox highlight on Page 2 of a 2-page MSA contract" width="100%" />
</p>

## Cross-Page Grounding & Diff Audit Workflow

<p align="center">
  <img src="docs/screenshots/contract-audit.png" alt="DocPulse AI 2-page MSA contract cross-page jump highlighting, Diff Audit summary, and Approved locked workflow banner" width="100%" />
</p>

## Interface Preview

| Intake Hub, Demo Samples & Batch Export | Enterprise ERP Webhook Push & Logs |
| :---: | :---: |
| ![Intake Home & Batch Export](docs/screenshots/intake-home.png) | ![Enterprise Webhook Push](docs/screenshots/webhook-push.png) |

| Visual Custom Schema Template Builder | ROI Quality & Prompt Tuning Dashboard |
| :---: | :---: |
| ![Custom Schema Template Builder](docs/screenshots/templates-editor.png) | ![ROI Quality & Analytics Dashboard](docs/screenshots/roi-analytics.png) |

---

## System Architecture

```mermaid
flowchart LR
    A["PDF / Image Upload<br/>(Batch & Mobile Camera)"] --> B["PyMuPDF Renderer<br/>& Text-Layer Parser"]
    B --> C{"Model-Agnostic Router (BYOK)"}
    C -->|"Vision / Multimodal"| D["OpenAI · Gemini · Claude<br/>(2D BBox Grounding)"]
    C -->|"Private / Self-Hosted"| E["Ollama · vLLM · Azure<br/>(OpenAI-Compatible)"]
    C -->|"Instant Demo"| F["Bilingual Commercial<br/>Sample Engine"]
    D & E & F --> G["Split-Screen Workbench<br/>(Bidirectional BBox Highlight)"]
    G --> Q["Grounded Ask AI Q&A<br/>(Clickable Visual Citations)"]
    G --> H["Human-in-the-Loop Review<br/>(Inline Diff + Approval Lock)"]
    H --> I["Styled Excel / CSV / JSON<br/>& ERP Webhook Push"]
    H --> J["ROI & Prompt Tuning<br/>Analytics Dashboard"]
```

---

## Quick Start

### Option 1: Docker One-Command Private Deployment (Recommended for Production)

```bash
# 1. Optional: configure your BYOK provider keys (OpenAI / Gemini / Claude / Self-Hosted)
cp backend/.env.example backend/.env

# 2. Build & start single-container full-stack app (FastAPI serves built React SPA)
docker compose up -d --build
```

Open **http://localhost:8000/?lang=en** (English) or **http://localhost:8000/?lang=zh** (Chinese).

### Option 2: Local Development

**Prerequisites**: Python 3.11+ and Node.js 20+.

```bash
# Backend
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

```bash
# Frontend (in a second terminal)
cd frontend
npm install
npm run dev
```

- Frontend Dev Server: `http://localhost:5173`
- Backend Swagger API Docs: `http://127.0.0.1:8000/docs`
- Windows users can also double-click `start-dev.bat` at the repository root.

---

## Environment Variables (`backend/.env` — BYOK)

| Variable | Default | Description |
| :--- | :--- | :--- |
| `OPENAI_API_KEY` | `""` | OpenAI API key for multimodal Vision extraction (`gpt-4o` / `gpt-4o-mini`) |
| `OPENAI_MODEL` | `gpt-4o-mini` | OpenAI Vision model ID |
| `GEMINI_API_KEY` | `""` | Google Gemini API key (multimodal PDF/image + 2D BBox extraction) |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Gemini model ID |
| `ANTHROPIC_API_KEY` | `""` | Anthropic Claude API key (high-accuracy multimodal & contract extraction) |
| `ANTHROPIC_MODEL` | `claude-3-5-sonnet-latest` | Claude model ID |
| `CUSTOM_LLM_BASE_URL` | `""` | Self-hosted (Ollama / vLLM / Azure) or optional low-cost OpenAI-compatible endpoint (e.g. DeepSeek) |
| `CUSTOM_LLM_API_KEY` | `""` | API key for the custom OpenAI-compatible endpoint (optional for local Ollama) |
| `CUSTOM_LLM_MODEL` | `""` | Model ID for the custom endpoint |
| `ENABLE_DEMO_MODE` | `true` | Enables zero-key bilingual commercial sample demos |

> **Data Privacy & Compliance**: DocPulse AI runs as a self-contained single Docker container inside your own VPC or on-premise server. Combine **BYOK** (OpenAI Enterprise / Azure OpenAI / Vertex / Claude) or a **local Ollama / vLLM** endpoint to keep sensitive invoices and contracts 100% within your compliance boundary.

---

## Project Structure

```text
docpulse-ai/
├── backend/
│   ├── app/
│   │   ├── api/            # health, templates, documents, exports, analytics
│   │   ├── services/       # pdf_parser, extractor (OpenAI/Gemini/Claude/Custom/Demo), demo_samples
│   │   ├── models.py       # SQLAlchemy ORM (Template, Document, Extraction, WebhookLog)
│   │   ├── schemas.py      # Pydantic v2 contracts
│   │   └── main.py         # FastAPI app + production SPA hosting
│   └── tests/              # End-to-end tests across all phases
├── frontend/
│   └── src/
│       ├── components/     # IntakeView, WorkbenchView, DocumentCanvas, TemplatesView, AnalyticsView, WebhookModal
│       ├── i18n/           # Bilingual EN/ZH dictionary & localized schema labels
│       └── lib/api.ts      # Typed API client
├── Dockerfile              # Multi-stage single-container production build
├── docker-compose.yml      # Private deployment orchestration
└── start-dev.bat           # Windows one-click dev launcher
```

---

## Custom Enterprise Adaptation & Contact

Need this workbench customized for your business documents (customs declarations, medical claims, purchase orders, ERP/SAP/Feishu/Airtable connectors, or on-premise deployment)?

- **Upwork**: [Hire me on Upwork](https://www.upwork.com/freelancers/~01e79ad52fe73d607e)
