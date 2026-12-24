"""数据库连接与会话管理。"""

from collections.abc import Generator
from fastapi import Request
from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings


connect_args = (
    {"check_same_thread": False}
    if settings.database_url.startswith("sqlite")
    else {}
)

engine = create_engine(
    settings.database_url,
    connect_args=connect_args,
    echo=False,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    """ORM 模型基类。"""


def get_db(request: Request) -> Generator[Session, None, None]:
    """FastAPI 依赖注入：提供请求级数据库会话。"""
    db = SessionLocal(bind=request.state.db_engine)
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """初始化所有数据表，并对已有 SQLite 库执行轻量幂等列迁移。"""
    from app import models  # noqa: F401

    Base.metadata.create_all(bind=engine)

    if settings.database_url.startswith("sqlite"):
        _ensure_sqlite_columns()


def _ensure_sqlite_columns() -> None:
    """为旧版 SQLite 数据库安全补齐新增字段（向后兼容升级）。"""
    migrations: dict[str, list[tuple[str, str]]] = {
        "templates": [
            ("validation_rules", "JSON NOT NULL DEFAULT '[]'"),
        ],
        "documents": [
            ("auto_classified", "BOOLEAN NOT NULL DEFAULT 0"),
            ("classification_confidence", "FLOAT"),
            ("classification_reason", "VARCHAR(255)"),
            ("job_stage", "VARCHAR(32) NOT NULL DEFAULT ''"),
            ("job_progress", "INTEGER NOT NULL DEFAULT 0"),
        ],
    }
    with engine.begin() as conn:
        for table_name, cols in migrations.items():
            existing = {
                row[1]
                for row in conn.execute(text(f"PRAGMA table_info({table_name})")).fetchall()
            }
            for col_name, col_ddl in cols:
                if col_name not in existing:
                    conn.execute(
                        text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_ddl}")
                    )
