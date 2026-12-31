"""文档任务聚合路由入口。

按职责拆分到以下子模块：
- `documents_common.py`：共享常量、异步进度缓存与上传暂存辅助；
- `documents_batch.py`：异步单文件上传、批量并发上传与进度轮询；
- `documents_review.py`：人工校对、审核门槛与重置；
- `documents_qa.py`：带视觉溯源的单文档 Ask AI；
- `documents_upload.py`：列表/详情、同步上传、Demo 样本、重提与删除。

本模块保留 `router` 与 `_ASYNC_JOB_PROGRESS` 等向后兼容导出，外部调用与测试无需改动导入路径。
"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.documents_batch import router as batch_router
from app.api.documents_common import (
    ALLOWED_EXTENSIONS,
    MAX_FILE_SIZE_BYTES,
    _ASYNC_JOB_PROGRESS,
    _job_status,
    _load_document_detail,
    _set_job_progress,
)
from app.api.documents_qa import router as qa_router
from app.api.documents_review import router as review_router
from app.api.documents_upload import router as upload_router

router = APIRouter()

# 注册顺序：静态与多段子路径路由先于单段 `/{document_id}` 路由注册
router.include_router(batch_router)
router.include_router(review_router)
router.include_router(qa_router)
router.include_router(upload_router)

__all__ = [
    "ALLOWED_EXTENSIONS",
    "MAX_FILE_SIZE_BYTES",
    "_ASYNC_JOB_PROGRESS",
    "_job_status",
    "_load_document_detail",
    "_set_job_progress",
    "router",
]
