# DocPulse AI — Enterprise Intelligent Document Processing (IDP) & Human-in-the-Loop Workbench

[![English](https://img.shields.io/badge/Language-English-indigo.svg)](./README.md)
[![简体中文](https://img.shields.io/badge/语言-简体中文-blue.svg)](./README_ZH.md)
![React 19](https://img.shields.io/badge/Frontend-React%2019%20%2B%20TypeScript%20%2B%20Tailwind%20v4-38bdf8)
![FastAPI](https://img.shields.io/badge/Backend-Python%20FastAPI%20%2B%20pypdfium2-10b981)
![AI Engines](https://img.shields.io/badge/AI-Model--Agnostic%20%7C%20Session%20BYOK%20(OpenAI%20%C2%B7%20Gemini%20%C2%B7%20Claude%20%C2%B7%20Local)-8b5cf6)
![Security](https://img.shields.io/badge/Security-SSRF%20Guard%20%C2%B7%20HMAC--SHA256%20Webhooks-059669)
![Docker](https://img.shields.io/badge/Deploy-Single%20Container%20Docker-2496ed)
[![CI](https://github.com/chengxiaomingcxm/Docpulse-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/chengxiaomingcxm/Docpulse-AI/actions/workflows/ci.yml)

**DocPulse AI** is a self-hosted **Intelligent Document Processing (IDP)** and **Human-in-the-Loop (HITL)** verification workbench built for real team workflows — commercial invoices (with multi-row line items), legal contracts, candidate resumes, logistics waybills, and custom industry documents.

Unlike fragile LLM chat wrappers, DocPulse AI closes the complete end-to-end production loop:

> **Auto-Classify Document Routing → Async 4-Step Multimodal Extraction (Flat Fields + Multi-Row Line Items) → Deterministic Math & Business Rule Validation → Collision-Free Visual BBox Grounding → Anti-Hallucination `Ask AI` Q&A → Inline Red/Green Human Diff Review & Locking → 3-Sheet Excel / HMAC-Signed Webhook / REST API → ROI & Prompt Tuning Analytics**

<p align="center">
  <a href="https://docpulse-ai-production.up.railway.app/?lang=en"><strong>🚀 Try Interactive Live Demo (No Sign-Up / Zero-Key · 15-Sec Guided Tour)</strong></a>
</p>

## 🎬 Product Demo Video (83-Sec End-to-End Walkthrough)

> Watch the complete workflow in action: **Visual BBox Grounding & Multi-Row Line Items → Real-Time Math Validation & Red/Green Diff Audit → Anti-Hallucination `Ask AI` Citations → Approve, 3-Sheet Excel & Signed ERP Webhook → Multi-Page Contract Cross-Page Jump → ROI Analytics, REST API & BYOK**.

https://github.com/user-attachments/assets/2edae650-d868-461d-9c83-9b15b0f602a1

<p align="center">
  <img src="docs/screenshots/workbench-diff.png" alt="DocPulse AI split-screen workbench with visual BBox grounding, multi-row line items, real-time financial math validation, and inline human Diff verification" width="100%" />
</p>

---

## Ready-to-Deploy Business Use Cases

| Vertical | What DocPulse AI Automates | Key Built-in Proof Points |
| :--- | :--- | :--- |
| **Finance & AP Automation** | Invoices, receipts, purchase orders, vendor bills | 3-row **Line Items table extraction**, real-time **financial math cross-check** (`Subtotal + Tax == Total`, `Sum(Line Items) == Subtotal`), 3-sheet Excel & signed ERP Webhook |
| **Legal & Contract Ops** | MSAs, service agreements, vendor contracts | Multi-page **cross-page BBox jump**, contract **date-order validation**, grounded **Ask AI** clause audit with strict anti-hallucination abstention |
| **HR & Recruiting (ATS)** | Unstructured PDF/image resumes & CVs | Batch upload with **Auto-Classify routing**, structured candidate schema, email regex check, bulk Excel/CSV/JSON export |
| **Logistics & Custom Verticals** | Air waybills, bills of lading, customs & medical forms | No-code **Schema Template Builder** (includes 1-click *International Air Waybill* starter) + **REST API** (`cURL` / `Python` / `Node.js`) for n8n, Make, Zapier & ERP |

---

## Core Capabilities

### 1. Multi-Row Line Items (`table`), Strict Amount Parsing & Review Exception Checklist
- **Flat + Nested Table Extraction**: Supports both scalar header fields and **multi-row `table` line items** (`description`, `qty`, `unit_price`, `amount`) with inline cell editing, add/delete rows, Diff tracking, and **row-level visual BBox highlighting** on the original document.
- **Strict Amount Parsing & Deterministic Rule Guardrails**: Dual-side validation engine (`backend/app/services/validator.py` + `frontend/src/lib/validator.ts`) supports `math_sum`, `table_sum`, `date_order`, and `regex` rules, accurately parsing accounting parentheses negatives (`(20.00)`), US/CN thousands (`1,234.56`), and European decimals (`1.234,56`). Missing or malformed line-item amounts are never silently skipped — errors pinpoint the exact row and cell (`missing_value` / `invalid_format` / `sum_mismatch`).
- **Actionable Review Exception Checklist**: Consolidates validation failures, missing/undetected fields, and low-confidence items into one top-of-panel checklist — clicking **`Locate`** jumps straight to the target field or table cell and highlights the source region on the canvas.

### 2. Auto-Classify Routing & Async 4-Step Pipeline
- **Auto-Classify & Template Routing (`template_id="auto"`)**: Drop mixed batches of invoices, contracts, and resumes without manually picking templates. Uses fast LLM classification when a key is active, with a bilingual weighted heuristic classifier fallback in zero-key mode, displaying `Auto-Routed` confidence badges in the queue and workbench.
- **Async Background Processing**: `POST /api/documents/upload-async` + `GET /api/documents/{id}/status` avoids gateway timeouts on large multi-page PDFs and powers a live **4-step progress bar** (`1. Render Pages → 2. Auto-Classify → 3. AI Extract → 4. BBox & Check`).

### 3. Bidirectional Visual Grounding & Smart Label Avoidance
- Side-by-side split workbench: interactive multi-page PDF/image canvas (`55%–200%` zoom, fit-width, all-boxes/active-only toggle) paired with the live verification form.
- **Collision-Aware BBox Labels**: Automatically detects adjacent bounding boxes above a target region (such as stacked invoice totals) and repositions floating labels to the side so neighboring figures are never obscured.
- Color-coded visual states: **Blue** (high confidence), **Dashed Amber** (low confidence `<80%`), **Emerald** (verified), **Violet** (human edited), **Cyan** (Ask AI / Line Item citation).

### 4. Grounded Document Q&A (`Ask AI` with Clickable Visual Citations)
- Built-in workbench chat tab for verifying tax discrepancies, liquidated damages, payment milestones, or candidate fit — every citation pill (`[1] P2`) jumps across pages and pulse-highlights the exact source line.
- **Strict Anti-Hallucination Abstention**: Distinguishes `Grounded · N source(s)` vs `Not in document` (refuses to fabricate facts), with 1-click **Add to Reviewer Notes** and zero-key demo support.

### 5. Model-Agnostic AI Routing & In-Browser Session BYOK
- **In-Browser Session BYOK**: Visitors can click **`Set BYOK Key`** in the top bar to test their own real PDFs/images with **OpenAI (`gpt-4o` / `gpt-4o-mini`)**, **Google Gemini (`gemini-3.5-flash-lite`)**, **Anthropic Claude (`claude-3-5-sonnet`)**, or **Custom OpenAI-Compatible** endpoints. Keys stay strictly in `sessionStorage` and are sent via per-request `X-BYOK-*` headers — never stored or logged on the server.
- **Private / Self-Hosted Ready**: Connect local **Ollama / vLLM** or **Azure OpenAI** via `CUSTOM_LLM_BASE_URL` for zero external data egress (GDPR / HIPAA friendly).
- **Zero-Key Bilingual Commercial Demo**: Includes a dismissible **15-second guided tour** and auto-generated English & Chinese commercial samples (3-row SaaS Invoice, 2-page MSA Contract, Tech Resume).

### 6. Human-in-the-Loop Approval Gate, Approved vs. Draft Excel Export & Developer API
- **Server-Enforced Approval & Lock Gate**: `PATCH /api/documents/{id}/review` re-runs deterministic validation on final fields before approving (blocking approval with `422` if error-level checks fail), and locks approved documents (`409` on edits/resets until explicitly reopened).
- **Inline Diff Audit & Shortcuts**: Live red-strikethrough (`AI Original`) → green (`Human Fix`) diffs, single-field revert, dedicated **Diff Audit** tab, 1-click **`Export Approved Excel`** on the locked banner, and shortcuts (`Alt+↓` Next Flagged, `Ctrl+Enter` Confirm & Next, `Ctrl+S` Save Draft).
- **Approved vs. Draft 3-Sheet Excel Export**: `POST /api/exports/download` defaults to approved-only formal delivery (`409` if unapproved drafts are included unless `allow_draft=true` is explicitly passed), clearly tagging filenames, `X-DocPulse-Export-Scope` headers, and the `Delivery State` column across `.xlsx` (**Sheet 1:** `Extracted_Data`, **Sheet 2:** `Diff_Audit_Trail`, **Sheet 3:** `Line_Items`), UTF-8 BOM `.csv`, and `.json`.
- **No Fake Example Fallback on Real Uploads**: Real file uploads with `provider="auto"` require a configured server or BYOK model instead of silently falling back to sample data; unmatched fields remain explicitly empty (`Not detected`, `bbox: null`) rather than injecting template examples or synthetic coordinates.
- **Developer REST API Modal & Production Webhooks**:
  - Click **`API`** in the header to copy ready-to-run `cURL`, `Python`, `Node.js`, and **HMAC-SHA256 verification** code for any template (or `auto`).
  - Webhook delivery includes `X-DocPulse-Timestamp` + `X-DocPulse-Signature` (`t=<ts>,v1=<hmac_sha256>`), custom signing secret, simulated/live push, delivery logs, and **1-click retry**.
- **ROI & Prompt Tuning Analytics**: Computes approved-document human agreement (unedited field rate) from real human diffs, labor minutes saved, real API token cost (demo runs excluded), per-engine latency, and **Top Corrected Fields**.

---

## Security & Production Hardening

DocPulse AI is hardened for both public cloud demos and private enterprise deployments:

- **Outbound SSRF Protection (`backend/app/services/url_security.py`)**: Strictly validates both Webhook `target_url` and `X-BYOK-Base-Url` against non-HTTP(S) schemes, embedded credentials, restricted hostnames (`localhost`, `*.local`, `*.internal`, `metadata.google.internal`), and DNS-resolved IPv4/IPv6 ranges (blocking loopback `127.0.0.0/8`, `::1`, RFC1918 private networks, AWS/GCP/Azure link-local metadata `169.254.169.254`, CGNAT / Alibaba Cloud metadata `100.64.0.0/10`, and IPv4-mapped IPv6 bypasses). Live Webhook requests enforce `follow_redirects=False` to prevent 302 redirect SSRF bypasses.
- **Zero-Storage Session BYOK**: User-supplied API keys are passed strictly via HTTP headers (`X-BYOK-*`) and never written to SQLite, disk, or application logs.
- **HMAC-SHA256 Signed Webhooks & Safe Secret Handling**: Every delivery signs `"{timestamp}.{raw_body}"` with SHA-256 HMAC. Retry secrets (`POST /api/exports/webhook/{log_id}/retry`) are accepted only via JSON request body or `X-DocPulse-Signing-Secret` header — never via URL query strings — keeping secrets out of proxy and gateway access logs.
- **On-Premise Flexibility**: Set `ALLOW_PRIVATE_NETWORK_URLS=true` in `backend/.env` only when deploying inside an isolated VPC to reach local Ollama or internal ERP endpoints.

---

## Interface Preview

### Grounded Document Q&A (`Ask AI` with Clickable Visual Citations)

<p align="center">
  <img src="docs/screenshots/ask-ai-citations.png" alt="DocPulse AI Ask AI grounded document Q&A tab with strict grounding badge, clickable cross-page citations, and cyan visual BBox highlight on Page 2 of a 2-page MSA contract" width="100%" />
</p>

### Cross-Page Grounding & Diff Audit Workflow

<p align="center">
  <img src="docs/screenshots/contract-audit.png" alt="DocPulse AI 2-page MSA contract cross-page jump highlighting, Diff Audit summary, and Approved locked workflow banner" width="100%" />
</p>

| Intake Hub, Quick Tour, Auto-Classify & Batch Export | Exception Checklist & Server-Enforced Approval Gate |
| :---: | :---: |
| ![Intake Home & Auto-Classify](docs/screenshots/intake-home.png) | ![Review Exception Checklist & Approval Gate](docs/screenshots/validation-alert.png) |

| HMAC-SHA256 Signed ERP Webhook & 1-Click Retry | Developer REST API & Automation Integration |
| :---: | :---: |
| ![HMAC-Signed ERP Webhook Push](docs/screenshots/webhook-push.png) | ![Developer REST API Integration Modal](docs/screenshots/api-integration.png) |

| Visual Custom Schema Template Builder | ROI Quality & Prompt Tuning Dashboard |
| :---: | :---: |
| ![Custom Schema Template Builder](docs/screenshots/templates-editor.png) | ![ROI Quality & Analytics Dashboard](docs/screenshots/roi-analytics.png) |

---

## System Architecture

```mermaid
flowchart LR
    A["PDF / Image Upload<br/>(Batch · Camera · Async Queue)"] --> B["pypdfium2 Renderer<br/>& Text-Layer Parser"]
    B --> CL["Auto-Classify Router<br/>(LLM or Bilingual Heuristic)"]
    CL --> C{"Model-Agnostic Router<br/>(Session BYOK → Server Env → Demo)"}
    C -->|"Vision / Multimodal"| D["OpenAI · Gemini · Claude<br/>(Flat Fields + Table Line Items + BBox)"]
    C -->|"Private / Self-Hosted"| E["Ollama · vLLM · Azure<br/>(SSRF-Guarded Base URL)"]
    C -->|"Zero-Key Demo"| F["Bilingual Commercial<br/>Sample Engine (3-Row Invoice)"]
    D & E & F --> V["Deterministic Validation Engine<br/>(Math Sum · Table Sum · Date · Regex)"]
    V --> G["Split-Screen Workbench<br/>(Smart-Avoidance BBox + Editable Table)"]
    G --> Q["Grounded Ask AI Q&A<br/>(Anti-Hallucination + Visual Citations)"]
    G --> H["Human-in-the-Loop Diff Review<br/>(Live Validation + Approval Lock)"]
    H --> I["3-Sheet Excel / CSV / JSON<br/>& HMAC-Signed Webhook (SSRF-Guarded)"]
    H --> J["ROI & Prompt Tuning<br/>Analytics Dashboard"]
```

---

## Core REST API Endpoints

Interactive OpenAPI / Swagger docs are served at **`/docs`**.

| Method & Path | Description |
| :--- | :--- |
| `GET /api/health` | Service health & configured server-side provider capabilities |
| `POST /api/documents/upload` | Synchronous upload + Auto-Classify (`template_id=auto`) + extraction + validation |
| `POST /api/documents/upload-async` | Asynchronous upload returning `202 Accepted` + `document_id` |
| `GET /api/documents/{id}/status` | Live 4-step job progress (`rendering` → `classifying` → `extracting` → `validating` → `completed`) |
| `POST /api/documents/demo/{sample_key}` | Generate & extract built-in bilingual commercial PDFs (`invoice` / `contract` / `resume`) |
| `PATCH /api/documents/{id}/review` | Save human edits (flat + `table` rows), recompute Diff & human agreement, approve/reject/reopen |
| `POST /api/documents/{id}/ask` | Grounded multi-turn document Q&A with clickable BBox citations |
| `GET/POST/PUT/DELETE /api/templates` | No-code extraction template & validation rule CRUD |
| `POST /api/exports/download` | Single/batch export to 3-sheet `.xlsx` (`Extracted_Data`, `Diff_Audit_Trail`, `Line_Items`), `.csv`, `.json` |
| `POST /api/exports/webhook` | Push HMAC-SHA256 signed JSON payload to simulated or SSRF-checked HTTP(S) endpoint |
| `POST /api/exports/webhook/{log_id}/retry` | Retry a previous Webhook delivery (secret passed via JSON body or `X-DocPulse-Signing-Secret` header) |
| `GET /api/analytics/overview` | ROI metrics, approved-document human agreement, real API latency/tokens & top corrected fields |

---

## Quick Start

### Option 1: Docker One-Command Private Deployment (Recommended)

```bash
# 1. Optional: configure BYOK provider keys (leave blank to run zero-key Demo Mode)
cp backend/.env.example backend/.env

# Set DOCPULSE_USERS in backend/.env before starting (see below).
# 2. Build & start single-container full-stack app (FastAPI serves built React SPA)
docker compose up -d --build
```

Docker and production require HTTP Basic credentials. Generate a distinct token for each account with `python -c "import secrets; print(secrets.token_urlsafe(32))"`. Set `DOCPULSE_USERS={"alice":"REPLACE_WITH_TOKEN"}` in backend/.env using at least 24 ASCII characters per token. Use lowercase account IDs with letters, digits, underscores or hyphens. Keep the env file private. Use the same-origin UI and HTTPS for network access, preserving the original host and scheme. Recreate the container after changing credentials. Each account has its own SQLite database in storage. Back up the entire volume and never reassign IDs. Local desktop mode without accounts retains its original database. Existing files are not automatically assigned to accounts.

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
# Frontend (second terminal)
cd frontend
npm install
npm run dev
```

- Frontend Dev Server: `http://localhost:5173`
- Backend Swagger Docs: `http://127.0.0.1:8000/docs`
- Windows users can double-click `start-dev.bat` at the repository root.

---

## Environment Variables (`backend/.env`)

| Variable | Default | Description |
| :--- | :--- | :--- |
| `OPENAI_API_KEY` | `""` | OpenAI API key for multimodal Vision extraction (`gpt-4o` / `gpt-4o-mini`) |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | OpenAI API base URL |
| `OPENAI_MODEL` | `gpt-4o-mini` | OpenAI Vision model ID |
| `GEMINI_API_KEY` | `""` | Google Gemini API key (multimodal PDF/image + 2D BBox grounding) |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Gemini model ID |
| `ANTHROPIC_API_KEY` | `""` | Anthropic Claude API key (high-accuracy contracts & complex layouts) |
| `ANTHROPIC_BASE_URL` | `https://api.anthropic.com` | Anthropic API base URL |
| `ANTHROPIC_MODEL` | `claude-3-5-sonnet-latest` | Claude model ID |
| `CUSTOM_LLM_BASE_URL` | `""` | Self-hosted (Ollama / vLLM / Azure) or OpenAI-compatible endpoint |
| `CUSTOM_LLM_API_KEY` | `""` | API key for custom endpoint (optional for local Ollama) |
| `CUSTOM_LLM_MODEL` | `""` | Model ID for custom endpoint |
| `ENABLE_DEMO_MODE` | `true` | Enables zero-key bilingual commercial sample demos |
| `DOCPULSE_USERS` | `{}` | JSON map of HTTP Basic account credentials (`{"alice":"24+char-token"}`); required for Docker / network access, with per-account isolated SQLite DB & file storage |
| `DOCPULSE_PUBLIC_DEMO` | `false` | Explicitly enables isolated ephemeral public demo sessions (only takes effect when `DOCPULSE_USERS` is empty) |
| `DOCPULSE_PUBLIC_DEMO_ORIGIN` | `""` | Optional comma-separated allowed `Origin` values for public demo write requests (defaults to same-origin) |
| `ALLOW_PRIVATE_NETWORK_URLS` | `false` | SSRF guard switch — keep `false` on public cloud; set `true` only in isolated on-premise networks for local Ollama/ERP |

---

## Automated Verification Suite

Every push to `main` and every pull request runs [`.github/workflows/ci.yml`](./.github/workflows/ci.yml):

| Job | What it proves |
| :--- | :--- |
| **Backend** | `ruff` runtime-error gate → `pytest` (112 cases) → the same suite through `tests/run_all.py`, proving the suite has no pytest-only dependency |
| **Frontend** | `oxlint` → `vitest` (24 cases) → `tsc -b` + production `vite build` |

Run it locally:

```bash
# Backend — pytest (recommended)
cd backend
python -m pip install -r requirements.txt -r requirements-dev.txt
python -m pytest tests -q

# Backend — no pytest required (offline / restricted network)
cd backend
python tests/run_all.py                          # whole suite
python tests/run_all.py test_health test_exports  # selected modules only
```

```bash
# Frontend
cd frontend
npm ci
npm test          # vitest
npm run build     # tsc -b && vite build
```

Tests are isolated from development data: `tests/support.py` points `DATABASE_URL` at
`backend/storage/test_docpulse.db`, deletes it on start, and every helper removes the
documents it created (including rendered page images).

Coverage: schema CRUD, bilingual PDF rendering & BBox grounding, Line Items table extraction &
3-sheet Excel export, deterministic financial math validation, Auto-Classify routing, async job
progress, grounded Ask AI + anti-hallucination abstention, HMAC-SHA256 Webhook signing & retry
(body/header only, never URL query), and SSRF protection across 9 restricted target vectors for
both Webhook targets and BYOK base URLs.

---

## Project Structure

```text
docpulse-ai/
├── backend/
│   ├── app/
│   │   ├── api/                 # health, templates, documents (sync/async/ask/review), exports, analytics
│   │   ├── services/
│   │   │   ├── pdf_parser.py    # pypdfium2 high-DPI renderer & BBox locator (scanned PDFs fall back to vision models)
│   │   │   ├── classifier.py    # Auto-Classify & template router (LLM + bilingual heuristic)
│   │   │   ├── extractor.py     # Model-agnostic extractor (OpenAI/Gemini/Claude/Custom/Demo + Line Items)
│   │   │   ├── validator.py     # Deterministic rule engine (math_sum, table_sum, date_order, regex)
│   │   │   ├── document_qa.py   # Grounded Document Q&A with clickable BBox citations
│   │   │   ├── runtime_byok.py  # Zero-storage per-request Session BYOK header parser
│   │   │   ├── url_security.py  # Outbound URL SSRF validator (IPv4/IPv6/DNS/Metadata guard)
│   │   │   └── demo_samples.py  # ReportLab bilingual EN/ZH commercial PDF generator (3-row invoice, 2p contract, resume)
│   │   ├── database.py          # SQLAlchemy session + idempotent SQLite column migration
│   │   ├── models.py            # ORM models (Template, Document, Extraction, WebhookLog)
│   │   ├── schemas.py           # Pydantic v2 contracts
│   │   ├── seed.py              # Built-in templates & validation rules seeder
│   │   └── main.py              # FastAPI app + single-container SPA hosting
│   └── tests/                   # pytest suite (112 cases) + framework-free run_all.py runner
├── frontend/
│   └── src/
│       ├── components/          # Header, IntakeView, WorkbenchView, DocumentCanvas, DocumentAskPanel,
│       │                        # TemplatesView, AnalyticsView, WebhookModal, ByokModal, ApiIntegrationModal
│       ├── i18n/                # Full EN/ZH bilingual dictionary & localized schema labels
│       ├── lib/                 # api.ts, byok.ts (sessionStorage), validator.ts (real-time math/rule engine)
│       └── types/               # Strict TypeScript API contracts
├── Dockerfile                   # Multi-stage single-container production build
├── docker-compose.yml           # Private deployment orchestration
└── start-dev.bat                # Windows one-click dev launcher
```

---

## Scope & Limitations

Read this before an enterprise evaluation. DocPulse AI is a **self-hosted, single-tenant
workbench**: it is production-shaped in the parts that matter for document work (BBox grounding,
deterministic validation, Diff audit trail, HMAC-signed webhooks, SSRF protection) and
deliberately out of scope in the parts below. These are boundaries, not hidden defects:

- **Lightweight built-in authentication only (no OAuth/SSO/RBAC).** Network and Docker
  deployments require HTTP Basic credentials via `DOCPULSE_USERS`, isolating each account into
  its own SQLite database and storage directory. There is no OIDC/SAML SSO, user self-signup,
  or fine-grained role hierarchy — put an authenticating gateway or reverse proxy in front if
  enterprise IdP integration is required.
- **SQLite is the shipped default.** `DATABASE_URL` accepts PostgreSQL, but the schema bootstrap
  and migrations have only been exercised against SQLite.
- **Async execution is in-process.** `/upload-async` schedules work via FastAPI `BackgroundTasks`
  (step progress `job_stage` / `job_progress` is persisted to the database so `/status` survives
  multi-worker reads, but an interrupted job will not auto-resume across restarts); wire a real
  broker (Redis / Celery / RQ) before scaling horizontally.
- **No OCR fallback for scanned PDFs.** Image-only pages depend on the multimodal model's vision;
  there is no Tesseract/PaddleOCR path.
- **File storage is local disk** (`backend/storage`), so the container is not stateless.
- **BYOK means you bring the model.** No bundled inference; with no key configured the app stays
  in deterministic Demo Mode.

---

## Custom Enterprise Adaptation & Contact

Need DocPulse AI tailored to your industry documents (AP invoices, purchase orders, customs declarations, medical claims, ERP/SAP/NetSuite/n8n/Zapier/Feishu connectors, or private VPC deployment)?

- **Portfolio**: [www.chengxiaoming.dev](https://www.chengxiaoming.dev)
- **Email**: [contact@chengxiaoming.dev](mailto:contact@chengxiaoming.dev)
