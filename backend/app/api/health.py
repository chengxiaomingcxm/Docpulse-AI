"""系统健康检查与模型引擎状态接口。"""

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import access
from app.config import settings
from app.database import get_db
from app.models import Document, Template
from app.schemas import SystemStatusOut


router = APIRouter(prefix="/api/health", tags=["系统状态"])


@router.get("", response_model=SystemStatusOut)
def get_system_status(db: Session = Depends(get_db)) -> SystemStatusOut:
    """返回服务健康状态、已配置的大模型引擎状态与基础统计数。"""
    template_count = db.scalar(select(func.count()).select_from(Template)) or 0
    document_count = db.scalar(select(func.count()).select_from(Document)) or 0

    return SystemStatusOut(
        status="ok",
        app_name=settings.app_name,
        providers={
            "openai": {
                "configured": settings.openai_configured,
                "model": settings.openai_model,
                "capability": "Multimodal Vision extraction + 2D BBox & PDF grounding (BYOK)",
            },
            "gemini": {
                "configured": settings.gemini_configured,
                "model": settings.gemini_model,
                "capability": "Native multimodal PDF/Image extraction + 2D BBox grounding (BYOK)",
            },
            "claude": {
                "configured": settings.claude_configured,
                "model": settings.anthropic_model,
                "capability": "High-accuracy multimodal & long-contract structured extraction (BYOK)",
            },
            "custom": {
                "configured": settings.custom_configured,
                "model": settings.effective_custom_model,
                "capability": "Self-hosted (Ollama / vLLM / Azure) & OpenAI-compatible endpoints",
            },
            "demo": {
                "configured": settings.enable_demo_mode,
                "model": "builtin-demo-engine",
                "capability": "Built-in zero-key interactive commercial demo engine",
            },
        },
        template_count=template_count,
        document_count=document_count,
        public_demo=bool(access.PUBLIC_DEMO),
    )
