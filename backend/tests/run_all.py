"""零依赖测试运行器：``python tests/run_all.py``。

用途：在无法安装 pytest 的机器（离线 / 受限网络）上仍然能跑完整套件，
也方便直接在终端看到每个用例的名字与失败堆栈。

在 CI 与日常开发中仍然推荐 ``pytest``：它会给出更好的断言内省与失败定位，
两者收集的是同一批 ``test_*`` 函数。
"""

from __future__ import annotations

import importlib
import inspect
import sys
import time
import traceback
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

SKIP_MODULES = {"conftest", "run_all", "support"}


def discover_modules(selected: list[str] | None = None) -> list[str]:
    """按文件名收集测试模块（排除支撑文件）；可只跑指定的几个模块。"""
    names = []
    for path in sorted(TESTS_DIR.glob("test_*.py")):
        if path.stem in SKIP_MODULES:
            continue
        if selected and path.stem not in selected:
            continue
        names.append(path.stem)
    return names


def iter_tests(module) -> list[tuple[str, object]]:
    """按定义顺序返回该模块内的 test_* 函数。"""
    tests = []
    for name, value in vars(module).items():
        if not name.startswith("test_") or not inspect.isfunction(value):
            continue
        if value.__module__ != module.__name__:
            continue
        tests.append((name, value))
    return tests


def main() -> int:
    import support

    selected = sys.argv[1:] or None
    modules = discover_modules(selected)
    passed = 0
    failures: list[tuple[str, str, str]] = []
    skipped = 0
    started = time.perf_counter()

    print(f"DocPulse test runner — {len(modules)} modules\n")

    for module_name in modules:
        module = importlib.import_module(module_name)
        for test_name, test_fn in iter_tests(module):
            label = f"{module_name}::{test_name}"
            if inspect.signature(test_fn).parameters:
                skipped += 1
                print(f"SKIP  {label}  (需要 pytest fixture)")
                continue
            try:
                test_fn()
            except Exception:  # noqa: BLE001  (runner 需要捕获一切以便继续)
                failures.append((module_name, test_name, traceback.format_exc()))
                print(f"FAIL  {label}")
            else:
                passed += 1
                print(f"ok    {label}")

    elapsed = time.perf_counter() - started
    print("\n" + "=" * 70)
    for module_name, test_name, trace in failures:
        print(f"\nFAILED {module_name}::{test_name}\n{trace}")
    print("=" * 70)
    print(
        f"passed={passed} failed={len(failures)} skipped={skipped} "
        f"in {elapsed:.1f}s"
    )
    support.cleanup_test_database()
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
