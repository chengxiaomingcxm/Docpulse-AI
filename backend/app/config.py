"""后端应用配置管理模块。"""

from pathlib import Path
from contextvars import ContextVar
from pydantic_settings import BaseSettings, SettingsConfigDict


import os

BASE_DIR = Path(os.getenv("DOCPULSE_HOME") or Path(__file__).resolve().parent.parent)
STORAGE_DIR = BASE_DIR / "storage"
UPLOADS_DIR = STORAGE_DIR / "uploads"
PAGES_DIR = STORAGE_DIR / "pages"


account_root: ContextVar[Path | None] = ContextVar("account_root", default=None)


def storage_root():
    return account_root.get() or STORAGE_DIR


class Settings(BaseSettings):
    """全局应用配置，支持从 .env 文件覆盖。"""

    docpulse_users: dict[str, str] = {}
    app_name: str = "DocPulse AI"
    app_env: str = "development"
    database_url: str = f"sqlite:///{(STORAGE_DIR / 'docpulse.db').as_posix()}"

    # OpenAI 配置（BYOK：原生多模态视觉提取 + 2D 坐标定位）
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"

    # Google Gemini 配置（BYOK：原生多模态 PDF/图片解析与 2D 坐标定位）
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"

    # Anthropic Claude 配置（BYOK：长文档与合同条款多模态提取）
    anthropic_api_key: str = ""
    anthropic_base_url: str = "https://api.anthropic.com"
    anthropic_model: str = "claude-3-5-sonnet-latest"

    # Custom / Self-Hosted OpenAI-Compatible（支持 Azure OpenAI、Ollama、vLLM 或可选低成本引擎）
    custom_llm_api_key: str = ""
    custom_llm_base_url: str = ""
    custom_llm_model: str = ""

    # 向后兼容旧版环境变量（如用户仍配置 DEEPSEEK_*，自动回退为 custom 引擎）
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-chat"

    # 演示模式：未配置外部模型 Key 时仍可完整体验样本提取与校对闭环
    enable_demo_mode: bool = True

    # 公开免登录演示模式：显式通过 DOCPULSE_PUBLIC_DEMO=true 开启（仅在未配置 DOCPULSE_USERS 时生效）
    docpulse_public_demo: bool = False
    # 可选：公开演示允许的跨域 Origin（逗号分隔）；留空时默认仅允许当前同源 request.base_url
    docpulse_public_demo_origin: str = ""

    # 出站 URL SSRF 防护开关：公开云端 Demo 默认禁止访问内网/回环/云元数据地址；
    # 私有化内网部署对接本地 Ollama / 内网 ERP 时可显式设为 true
    allow_private_network_urls: bool = False

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def openai_configured(self) -> bool:
        return bool(self.openai_api_key.strip())

    @property
    def gemini_configured(self) -> bool:
        return bool(self.gemini_api_key.strip())

    @property
    def claude_configured(self) -> bool:
        return bool(self.anthropic_api_key.strip())

    @property
    def effective_custom_api_key(self) -> str:
        return (self.custom_llm_api_key or self.deepseek_api_key).strip()

    @property
    def effective_custom_base_url(self) -> str:
        if self.custom_llm_base_url.strip():
            return self.custom_llm_base_url.strip()
        if self.deepseek_api_key.strip():
            return self.deepseek_base_url.strip()
        return ""

    @property
    def effective_custom_model(self) -> str:
        if self.custom_llm_model.strip():
            return self.custom_llm_model.strip()
        if self.deepseek_api_key.strip():
            return self.deepseek_model.strip()
        return "local-model"

    @property
    def custom_configured(self) -> bool:
        # 本地 Ollama / vLLM 可能不需要真实 Key，只要配了 BASE_URL + MODEL 或配了 Key 即视为可用
        has_custom = bool(self.custom_llm_base_url.strip() and self.custom_llm_model.strip())
        has_legacy = bool(self.deepseek_api_key.strip())
        return has_custom or has_legacy


settings = Settings()
PUBLIC_DEMO = settings.docpulse_public_demo and not settings.docpulse_users
if PUBLIC_DEMO:
    settings.enable_demo_mode = True
    # Visitors may use their own keys, never credentials from the host.
    settings.openai_api_key = settings.gemini_api_key = settings.anthropic_api_key = ""
    settings.custom_llm_api_key = settings.deepseek_api_key = settings.custom_llm_base_url = ""
    settings.allow_private_network_urls = False

# 确保存储目录存在
STORAGE_DIR.mkdir(parents=True, exist_ok=True)
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
PAGES_DIR.mkdir(parents=True, exist_ok=True)
