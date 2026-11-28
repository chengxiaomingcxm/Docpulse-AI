"""系统健康检查与模型引擎状态接口。"""

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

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
            "gemini": {
                "configured": settings.gemini_configured,
                "model": settings.gemini_model,
                "capability": "多模态 PDF/图片原生提取 + 2D 坐标框定位",
            },
            "deepseek": {
                "configured": settings.deepseek_configured,
                "model": settings.deepseek_model,
                "capability": "电子 PDF 文本坐标回溯 + 高性价比结构化抽取",
            },
            "demo": {
                "configured": settings.enable_demo_mode,
                "model": "builtin-demo-engine",
                "capability": "内置商业样本免 Key 实时演示引擎",
            },
        },
        template_count=template_count,
        document_count=document_count,
    )
