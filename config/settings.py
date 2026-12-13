"""
LoL AI Analyst - 應用程式全域設定模組

集中管理所有環境變數與應用程式設定。
嚴格區分 Account-V1 與 Match-V5 之 Regional Routing 設定：
- Account-V1 使用獨立的 Account Regional Routing (例如: asia, americas, europe)
- Match-V5 使用獨立的 Match Regional Routing (例如: 台服 TW2 為 sea, 韓服 KR 為 asia)
- 兩者不可共用同一個設定值。
"""

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Optional
from dotenv import load_dotenv

# 專案根目錄
BASE_DIR = Path(__file__).resolve().parent.parent

# 載入 .env 檔案（若存在）
ENV_PATH = BASE_DIR / ".env"
if ENV_PATH.exists():
    load_dotenv(dotenv_path=ENV_PATH)
else:
    load_dotenv()


# 平台代碼 (Platform) 到 Account-V1 區域路由 (Regional Routing) 之映射
DEFAULT_PLATFORM_TO_ACCOUNT_REGION: Dict[str, str] = {
    "tw2": "asia",
    "kr": "asia",
    "jp1": "asia",
    "vn2": "asia",
    "sg2": "asia",
    "ph2": "asia",
    "th2": "asia",
    "na1": "americas",
    "br1": "americas",
    "la1": "americas",
    "la2": "americas",
    "euw1": "europe",
    "eun1": "europe",
    "tr1": "europe",
    "ru": "europe",
    "oc1": "sea",
}

# 平台代碼 (Platform) 到 Match-V5 區域路由 (Regional Routing) 之映射
# 注意：台服 TW2 的 Match-V5 屬於 sea，韓服 KR 屬於 asia
DEFAULT_PLATFORM_TO_MATCH_REGION: Dict[str, str] = {
    "tw2": "sea",
    "vn2": "sea",
    "sg2": "sea",
    "ph2": "sea",
    "th2": "sea",
    "kr": "asia",
    "jp1": "asia",
    "na1": "americas",
    "br1": "americas",
    "la1": "americas",
    "la2": "americas",
    "euw1": "europe",
    "eun1": "europe",
    "tr1": "europe",
    "ru": "europe",
    "oc1": "sea",
}


@dataclass(frozen=True)
class Settings:
    """應用程式設定類別"""

    # 基礎資訊
    APP_NAME: str = "LoL AI Analyst"
    APP_VERSION: str = "0.2.0-phase2-prep"
    APP_ENV: str = os.getenv("APP_ENV", "development")
    DEBUG: bool = os.getenv("DEBUG", "True").lower() in ("true", "1", "yes")

    # 專案路徑
    BASE_DIR: Path = BASE_DIR

    # Riot Games API 設定
    RIOT_API_KEY: str = os.getenv("RIOT_API_KEY", "").strip()
    RIOT_DEFAULT_PLATFORM: str = os.getenv("RIOT_DEFAULT_PLATFORM", "tw2").lower().strip()
    
    # 獨立的 Account-V1 與 Match-V5 路由設定（不可共用相同設定）
    RIOT_ACCOUNT_REGION: str = os.getenv("RIOT_ACCOUNT_REGION", "asia").lower().strip()
    RIOT_MATCH_REGION: str = os.getenv("RIOT_MATCH_REGION", "sea").lower().strip()

    # API 請求設定
    RIOT_REQUEST_TIMEOUT: int = int(os.getenv("RIOT_REQUEST_TIMEOUT", "10"))
    RIOT_MAX_RETRIES: int = int(os.getenv("RIOT_MAX_RETRIES", "3"))
    RIOT_BACKOFF_FACTOR: float = float(os.getenv("RIOT_BACKOFF_FACTOR", "1.5"))

    # 路由映射表
    PLATFORM_TO_ACCOUNT_MAP: Dict[str, str] = field(default_factory=lambda: DEFAULT_PLATFORM_TO_ACCOUNT_REGION)
    PLATFORM_TO_MATCH_MAP: Dict[str, str] = field(default_factory=lambda: DEFAULT_PLATFORM_TO_MATCH_REGION)

    # GroqCloud LLM 設定 (Phase 6 開始使用)
    GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "").strip()
    GROQ_MODEL: str = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile").strip()

    # 資料庫設定 (Phase 7 開始使用)
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///lol_ai_analyst.db").strip()

    @property
    def is_riot_api_configured(self) -> bool:
        """檢查 Riot API Key 是否已設定 (非空且非範例佔位文字)"""
        return bool(
            self.RIOT_API_KEY
            and not self.RIOT_API_KEY.startswith("RGAPI-your-")
            and len(self.RIOT_API_KEY) > 10
        )

    @property
    def is_groq_api_configured(self) -> bool:
        """檢查 Groq API Key 是否已設定 (非空且非範例佔位文字)"""
        return bool(
            self.GROQ_API_KEY
            and not self.GROQ_API_KEY.startswith("gsk_your-")
            and len(self.GROQ_API_KEY) > 10
        )

    def get_account_region(self, platform: Optional[str] = None) -> str:
        """
        取得特定平台對應之 Account-V1 Regional Routing。
        台服 TW2 與韓服 KR 之 Account-V1 均為 asia。
        """
        plat = (platform or self.RIOT_DEFAULT_PLATFORM).lower().strip()
        return self.PLATFORM_TO_ACCOUNT_MAP.get(plat, self.RIOT_ACCOUNT_REGION)

    def get_match_region(self, platform: Optional[str] = None) -> str:
        """
        取得特定平台對應之 Match-V5 Regional Routing。
        注意：台服 TW2 之 Match-V5 為 sea，韓服 KR 之 Match-V5 為 asia。
        """
        plat = (platform or self.RIOT_DEFAULT_PLATFORM).lower().strip()
        return self.PLATFORM_TO_MATCH_MAP.get(plat, self.RIOT_MATCH_REGION)

    def get_account_base_url(self, platform: Optional[str] = None) -> str:
        """取得 Account-V1 服務基底 URL"""
        region = self.get_account_region(platform)
        return f"https://{region}.api.riotgames.com"

    def get_match_base_url(self, platform: Optional[str] = None) -> str:
        """取得 Match-V5 服務基底 URL"""
        region = self.get_match_region(platform)
        return f"https://{region}.api.riotgames.com"

    def mask_key(self, key: str) -> str:
        """安全遮蔽金鑰字串，避免洩漏機密資訊"""
        if not key:
            return "未設定"
        if len(key) <= 8:
            return "********"
        return f"{key[:4]}****{key[-4:]}"

    def get_status_summary(self) -> dict:
        """取得安全且適合 UI / 日誌顯示的設定摘要"""
        default_account_region = self.get_account_region()
        default_match_region = self.get_match_region()

        return {
            "app_name": self.APP_NAME,
            "app_version": self.APP_VERSION,
            "environment": self.APP_ENV,
            "debug": self.DEBUG,
            "riot_api_configured": self.is_riot_api_configured,
            "riot_api_key_masked": self.mask_key(self.RIOT_API_KEY) if self.is_riot_api_configured else "未設定 (Phase 2 啟用)",
            "riot_default_platform": self.RIOT_DEFAULT_PLATFORM,
            "riot_account_region": default_account_region,
            "riot_match_region": default_match_region,
            "riot_request_timeout": self.RIOT_REQUEST_TIMEOUT,
            "riot_max_retries": self.RIOT_MAX_RETRIES,
            "groq_api_configured": self.is_groq_api_configured,
            "groq_api_key_masked": self.mask_key(self.GROQ_API_KEY) if self.is_groq_api_configured else "未設定 (Phase 4 啟用)",
            "groq_model": self.GROQ_MODEL,
            "database_url": self.DATABASE_URL,
        }


# 全域單例設定實例
settings = Settings()
