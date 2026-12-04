"""pytest 入口：必须先导入 support，确保 DATABASE_URL 在 app.config 之前生效。

本文件是套件里唯一依赖 pytest 的地方；其余测试模块保持框架无关，
因此 ``python tests/run_all.py`` 也能完整跑通。
"""

from __future__ import annotations

import sys
from pathlib import Path

# 兼容 pytest 的 prepend/importlib 两种导入模式：先把 tests/ 放进 sys.path，
# 再导入 support（它负责设置 DATABASE_URL 并在 app.config 之前生效）。
TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

import support  # noqa: E402,F401  (仅为了导入副作用：环境变量、sys.path、清空测试库)


def pytest_sessionfinish(session, exitstatus) -> None:
    """整套测试结束后关闭共享 client 并删除一次性数据库。"""
    del session, exitstatus
    support.cleanup_test_database()
