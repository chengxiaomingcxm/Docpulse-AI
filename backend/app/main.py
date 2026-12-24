"""DocPulse AI FastAPI 应用入口。"""

from contextlib import asynccontextmanager
from anyio import CapacityLimiter
from pathlib import Path
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from app.access import AccountAccess, account_engines
from app.models import Document
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api import analytics, documents, exports, health, templates
from app.config import storage_root, settings
from app.database import SessionLocal, get_db, init_db
from app.seed import seed_builtin_templates


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """应用启动生命周期：初始化数据库表并写入预置商业模板。"""
    _app.state.job_limit = CapacityLimiter(3)
    init_db()
    with SessionLocal() as db:
        seed_builtin_templates(db)
    with account_engines(settings.docpulse_users) as engines:
        _app.state.account_engines = engines
        yield


app = FastAPI(
    title=settings.app_name,
    description="Model-Agnostic AI Document Extraction & Human-in-the-Loop Diff Review Workbench API (BYOK: OpenAI, Gemini, Claude & Self-Hosted LLMs)",
    version="0.1.0",
    lifespan=lifespan,
)

# 开发期允许前端 Vite 服务跨域访问
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_middleware(AccountAccess)

# 注册核心 API 路由
app.include_router(health.router)
app.include_router(templates.router)
app.include_router(documents.router)
app.include_router(exports.router)
app.include_router(analytics.router)

@app.get("/static/pages/{doc_id}/page_{number}.png", include_in_schema=False)
def document_page(doc_id: str, number: int, db: Session = Depends(get_db)):
    doc = db.get(Document, doc_id)
    if doc is None or not 1 <= number <= doc.page_count:
        raise HTTPException(status_code=404)
    path = storage_root() / "pages" / doc.id / f"page_{number}.png"
    if not path.is_file():
        raise HTTPException(status_code=404)
    return FileResponse(path, media_type="image/png", headers={"Cache-Control": "private, no-store"})


# 生产模式：如果前端已构建 dist 目录，则自动由 FastAPI 单进程托管
import sys
FRONTEND_DIST = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent.parent)) / "frontend" / "dist"
if FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend-spa")
