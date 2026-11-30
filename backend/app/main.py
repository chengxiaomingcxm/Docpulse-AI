"""DocPulse AI FastAPI 应用入口。"""

from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api import analytics, documents, exports, health, templates
from app.config import PAGES_DIR, settings
from app.database import SessionLocal, init_db
from app.seed import seed_builtin_templates


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """应用启动生命周期：初始化数据库表并写入预置商业模板。"""
    init_db()
    with SessionLocal() as db:
        seed_builtin_templates(db)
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

# 注册核心 API 路由
app.include_router(health.router)
app.include_router(templates.router)
app.include_router(documents.router)
app.include_router(exports.router)
app.include_router(analytics.router)

# 挂载文档页面渲染图片静态目录
app.mount("/static/pages", StaticFiles(directory=str(PAGES_DIR)), name="document-pages")

# 生产模式：如果前端已构建 dist 目录，则自动由 FastAPI 单进程托管
FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend-spa")
