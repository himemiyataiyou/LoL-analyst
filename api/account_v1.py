"""
LoL AI Analyst - Account-V1 API 客戶端模組

負責將召喚師之 Riot ID (Game Name + Tagline) 解析為 Riot 專屬全域唯一識別碼 (PUUID)。
嚴格使用 Account-V1 Regional Routing (例如: asia, americas, europe)。
"""

from typing import Any, Dict, Optional
import urllib.parse
from config.settings import settings
from utils.logger import get_logger
from api.base_client import BaseRiotClient

logger = get_logger(__name__)


class AccountV1Client(BaseRiotClient):
    """
    Riot Account-V1 專用客戶端
    端點參照：/riot/account/v1/accounts/by-riot-id/{gameName}/{tagLine}
    """

    def get_account_by_riot_id(
        self,
        game_name: str,
        tag_line: str,
        platform: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        透過 Riot ID 查詢召喚師帳號資訊與 PUUID

        Args:
            game_name: 遊戲名稱 (例如: Faker)
            tag_line: 標籤代碼 (例如: KR1 或 TW2，不需包含 #)
            platform: 伺服器平台代碼 (例如: tw2, kr)，將自動轉換為 Account-V1 Regional Routing

        Returns:
            Dict[str, Any]: 包含 puuid, gameName, tagLine 之字典
        """
        clean_game_name = game_name.strip()
        clean_tag_line = tag_line.strip().lstrip("#")

        if not clean_game_name or not clean_tag_line:
            raise ValueError("遊戲名稱 (game_name) 與標籤代碼 (tag_line) 不可為空。")

        # 取得對應之 Account-V1 區域路由基底 URL (例如: https://asia.api.riotgames.com)
        base_url = settings.get_account_base_url(platform)

        # URL 編碼防止特殊字元造成請求失敗
        encoded_game_name = urllib.parse.quote(clean_game_name)
        encoded_tag_line = urllib.parse.quote(clean_tag_line)

        url = f"{base_url}/riot/account/v1/accounts/by-riot-id/{encoded_game_name}/{encoded_tag_line}"

        logger.info(
            "正在透過 Account-V1 查詢 Riot ID: %s#%s (路由節點: %s)",
            clean_game_name, clean_tag_line, settings.get_account_region(platform)
        )

        data = self.request("GET", url)
        return data

    def get_account_by_puuid(
        self,
        puuid: str,
        platform: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        透過 PUUID 查詢召喚師帳號資訊

        Args:
            puuid: 召喚師 PUUID
            platform: 伺服器平台代碼

        Returns:
            Dict[str, Any]: 包含 puuid, gameName, tagLine 之字典
        """
        clean_puuid = puuid.strip()
        if not clean_puuid:
            raise ValueError("PUUID 不可為空。")

        base_url = settings.get_account_base_url(platform)
        url = f"{base_url}/riot/account/v1/accounts/by-puuid/{clean_puuid}"

        return self.request("GET", url)
