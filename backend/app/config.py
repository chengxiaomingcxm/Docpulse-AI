"""后端应用配置管理模块。"""

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent
STORAGE_DIR = BASE_DIR / "storage"
UPLOADS_DIR = STORAGE_DIR / "uploads"
PAGES_DIR = STORAGE_DIR / "pages"


class Settings(BaseSettings):
    """全局应用配置，支持从 .env 文件覆盖。"""

    app_name: str = "DocPulse AI"
    app_env: str = "development"
    database_url: str = f"sqlite:///{(STORAGE_DIR / 'docpulse.db').as_posix()}"

    # Gemini 配置
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    # DeepSeek 配置
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-chat"

    # 演示模式：未配置外部模型 Key 时仍可完整体验样本提取与校对闭环
    enable_demo_mode: bool = True

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def gemini_configured(self) -> bool:
        return bool(self.gemini_api_key.strip())

    @property
    def deepseek_configured(self) -> bool:
        return bool(self.deepseek_api_key.strip())


settings = Settings()

# 确保存储目录存在
STORAGE_DIR.mkdir(parents=True, exist_ok=True)
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
PAGES_DIR.mkdir(parents=True, exist_ok=True)
