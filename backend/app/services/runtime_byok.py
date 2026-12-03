"""运行时前端临时 BYOK（Bring Your Own Key）透传解析器。

安全约束：
- 仅从当前 HTTP 请求头读取用户临时填入的 LLM Key / BaseURL / Model；
- 绝不打印日志、绝不写入数据库或磁盘；
- 优先级：前端请求头临时 BYOK > 服务端 .env 配置 > 内置 Demo 演示引擎。
"""

from __future__ import annotations

from dataclasses import dataclass
from fastapi import HTTPException, Request

from app.services.url_security import validate_outbound_url


VALID_BYOK_PROVIDERS = {"openai", "gemini", "claude", "custom"}


@dataclass(frozen=True)
class RuntimeBYOK:
    """单次请求的临时 BYOK 模型覆盖配置。"""

    provider: str = ""
    api_key: str = ""
    base_url: str = ""
    model: str = ""

    @property
    def is_active(self) -> bool:
        if self.provider not in VALID_BYOK_PROVIDERS:
            return False
        if self.provider == "custom":
            return bool(self.base_url and self.model) or bool(self.api_key)
        return bool(self.api_key)

    def has_provider(self, provider: str) -> bool:
        return self.is_active and self.provider == provider


def extract_runtime_byok(request: Request) -> RuntimeBYOK | None:
    """FastAPI 依赖注入：从请求头提取可选的临时 BYOK 配置。"""
    provider = (request.headers.get("x-byok-provider") or "").strip().lower()
    api_key = (request.headers.get("x-byok-api-key") or "").strip()
    base_url = (request.headers.get("x-byok-base-url") or "").strip()
    model = (request.headers.get("x-byok-model") or "").strip()

    if not provider and not api_key and not base_url:
        return None

    # 若用户提供了自定义 Base URL，强制执行 SSRF 防护校验（拦截回环/内网/云元数据地址）
    if base_url:
        try:
            base_url = validate_outbound_url(base_url, field_name="X-BYOK-Base-Url")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    # 若未显式传 provider 但传了 key，根据常见前缀智能推断
    if not provider and api_key:
        if api_key.startswith("sk-ant-"):
            provider = "claude"
        elif api_key.startswith("AIza"):
            provider = "gemini"
        elif base_url:
            provider = "custom"
        else:
            provider = "openai"

    cfg = RuntimeBYOK(
        provider=provider,
        api_key=api_key,
        base_url=base_url,
        model=model,
    )
    return cfg if cfg.is_active else None
