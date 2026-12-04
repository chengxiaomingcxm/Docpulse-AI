"""测试公共支撑层：隔离数据库、复用 TestClient、自动清理文档。

设计约束
--------
本目录下每个 ``test_*.py`` 都是**普通 pytest 模块**：只包含模块级
``test_*`` 函数，不依赖 fixture、不使用 parametrize。这样可以同时支持三种运行方式：

* CI 里 ``pytest``（配置见 ``backend/pyproject.toml``）；
* 离线机器上 ``python tests/run_all.py``（无需安装 pytest）；
* 在 IDE 里单独运行某个 ``test_*`` 函数（无需 fixture，直接可执行）。

数据隔离
--------
测试绝不写入 ``storage/docpulse.db``：``DATABASE_URL`` 被固定指向
``storage/test_docpulse.db``，并在导入时删除旧文件，保证每次运行都从种子数据开始。
所有通过辅助函数创建的文档都会在退出时删除（含渲染出的页面图片）。
"""

from __future__ import annotations

import atexit
import os
import sys
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
from typing import Any, Iterator

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

TEST_DB_PATH = BACKEND_DIR / "storage" / "test_docpulse.db"

# 必须在任何模块导入 app.config 之前完成设置：Settings 在导入时即读取环境变量。
os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH.as_posix()}"

# 清掉上一次运行的数据库，确保内置模板与文档计数从零开始。
# Windows 上若上一次运行的进程仍持有文件句柄，删除会失败；此时沿用现有库即可。
try:
    TEST_DB_PATH.unlink(missing_ok=True)
except OSError:
    pass

from fastapi.testclient import TestClient  # noqa: E402  (env 必须先设置)

from app.config import PAGES_DIR  # noqa: E402
from app.main import app  # noqa: E402


_shared_client: TestClient | None = None


@contextmanager
def client_session() -> Iterator[TestClient]:
    """返回进程内共享的 TestClient（建表 + 种子只执行一次）。

    用例之间通过 ``demo_document`` / ``uploaded_sample`` 各自清理自己创建的文档，
    因此共享同一个 client 不会产生相互污染；相比每个用例重建 lifespan，
    整套用例的耗时从分钟级降到秒级。
    """
    global _shared_client
    if _shared_client is None:
        _shared_client = TestClient(app)
        _shared_client.__enter__()
    yield _shared_client


def close_shared_client() -> None:
    """关闭共享 client（由 run_all / conftest 在退出时调用）。"""
    global _shared_client
    if _shared_client is not None:
        _shared_client.__exit__(None, None, None)
        _shared_client = None


def cleanup_test_database() -> None:
    """关闭 client、释放连接池并删除一次性数据库（容忍 Windows 文件锁）。"""
    from app.database import engine

    close_shared_client()
    engine.dispose()
    try:
        TEST_DB_PATH.unlink(missing_ok=True)
    except OSError:
        pass


atexit.register(close_shared_client)


def delete_document(client: TestClient, document_id: str) -> None:
    """删除文档记录与磁盘文件；测试收尾用，失败不应掩盖真正的断言错误。"""
    client.delete(f"/api/documents/{document_id}")


@contextmanager
def demo_document(
    client: TestClient,
    sample_key: str,
    *,
    provider: str = "demo",
    lang: str = "zh",
) -> Iterator[dict[str, Any]]:
    """一键加载内置商业样本，退出时自动删除。

    ``sample_key`` 取值：``invoice`` / ``contract`` / ``resume``。
    """
    res = client.post(
        f"/api/documents/demo/{sample_key}",
        params={"provider": provider, "lang": lang},
    )
    assert res.status_code == 201, f"demo/{sample_key} 加载失败: {res.text}"
    doc = res.json()
    try:
        yield doc
    finally:
        delete_document(client, doc["id"])


@contextmanager
def uploaded_sample(
    client: TestClient,
    sample_key: str,
    *,
    template_id: str = "auto",
    provider: str = "demo",
    lang: str = "en",
) -> Iterator[dict[str, Any]]:
    """以真实文件上传的方式导入内置样本（用于验证上传 / 自动分类链路）。"""
    from app.services.demo_samples import ensure_demo_sample_pdf

    pdf_path = ensure_demo_sample_pdf(sample_key, lang=lang)
    with open(pdf_path, "rb") as fp:
        res = client.post(
            "/api/documents/upload",
            data={"template_id": template_id, "provider": provider},
            files={"file": (pdf_path.name, fp, "application/pdf")},
        )
    assert res.status_code == 201, f"上传 {sample_key} 失败: {res.text}"
    doc = res.json()
    try:
        yield doc
    finally:
        delete_document(client, doc["id"])


def png_bytes() -> bytes:
    """生成一张纯色 PNG，用于验证图片上传路径。"""
    from PIL import Image

    img = Image.new("RGB", (800, 600), color=(248, 250, 252))
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def ai_fields(doc: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """把 ``extraction.ai_fields`` 转成 ``{key: field}``。"""
    extraction = doc.get("extraction") or {}
    return {item["key"]: item for item in extraction.get("ai_fields", [])}


def reviewed_fields(doc: dict[str, Any]) -> list[dict[str, Any]]:
    """返回人工校对字段列表（首次创建时与 AI 原值一致）。"""
    extraction = doc.get("extraction") or {}
    return extraction.get("reviewed_fields", [])


def review_payload(
    doc: dict[str, Any],
    overrides: dict[str, Any] | None = None,
    *,
    action: str = "save_draft",
    reviewed: bool = True,
    note: str = "",
) -> dict[str, Any]:
    """构造 ``PATCH /review`` 请求体：在现有字段上覆盖指定 key 的值。"""
    overrides = overrides or {}
    fields = [
        {
            "key": item["key"],
            "value": overrides.get(item["key"], item.get("value", "")),
            "reviewed": reviewed,
        }
        for item in reviewed_fields(doc)
    ]
    return {"fields": fields, "action": action, "reviewer_note": note}


def validation_map(doc: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """把 ``validation_results`` 转成 ``{rule_id: result}``。"""
    return {item["rule_id"]: item for item in doc.get("validation_results", [])}


def page_dir(document_id: str) -> Path:
    """返回文档渲染页面图片所在目录。"""
    return PAGES_DIR / document_id
