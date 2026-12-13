"""
LoL AI Analyst - Match-V5 API 客戶端模組

負責查詢召喚師近期對戰 ID 清單與特定對戰之完整數據。
嚴格遵守 Match-V5 獨立 Regional Routing：
- 台服 TW2 屬於 sea (https://sea.api.riotgames.com)
- 韓服 KR 屬於 asia (https://asia.api.riotgames.com)
- 整合線程安全記憶體快取 (MatchCache)，避免重複請求已結束之不可變比賽數據。
"""

from typing import Any, Dict, List, Optional
from config.settings import settings
from utils.logger import get_logger
from api.base_client import BaseRiotClient
from api.cache import MatchCache, default_match_cache

logger = get_logger(__name__)


class MatchV5Client(BaseRiotClient):
    """
    Riot Match-V5 專用客戶端
    端點參照：
    - 比賽 ID 清單：/lol/match/v5/matches/by-puuid/{puuid}/ids
    - 比賽詳情：/lol/match/v5/matches/{matchId}
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        cache: Optional[MatchCache] = None,
        **kwargs,
    ):
        """
        初始化 Match-V5 客戶端

        Args:
            api_key: 自訂 API Key
            cache: 比賽資料快取實例，若為 None 則使用全域 default_match_cache
            **kwargs: 傳遞予 BaseRiotClient 之參數 (timeout, max_retries, session 等)
        """
        super().__init__(api_key=api_key, **kwargs)
        self.cache = cache if cache is not None else default_match_cache

    def get_match_ids_by_puuid(
        self,
        puuid: str,
        platform: Optional[str] = None,
        count: int = 20,
        start: int = 0,
        queue: Optional[int] = None,
        match_type: Optional[str] = None,
    ) -> List[str]:
        """
        透過 PUUID 取得歷史比賽 ID 列表

        Args:
            puuid: 召喚師 PUUID
            platform: 伺服器平台代碼 (TW2 將導向 sea, KR 將導向 asia)
            count: 獲取筆數 (預設 20，最大 100)
            start: 起始索引 (預設 0)
            queue: 佇列類型 (例如: 420 為單雙排積分賽 Ranked Solo/Duo)
            match_type: 比賽類型 (例如: 'ranked', 'normal', 'tourney', 'tutorial')

        Returns:
            List[str]: 比賽 ID 列表 (例如: ['TW2_12345678', ...])
        """
        clean_puuid = puuid.strip()
        if not clean_puuid:
            raise ValueError("PUUID 不可為空。")

        base_url = settings.get_match_base_url(platform)
        url = f"{base_url}/lol/match/v5/matches/by-puuid/{clean_puuid}/ids"

        params: Dict[str, Any] = {
            "start": max(0, start),
            "count": min(max(1, count), 100),
        }
        if queue is not None:
            params["queue"] = queue
        if match_type is not None:
            params["type"] = match_type

        logger.info(
            "透過 Match-V5 查詢比賽清單: PUUID=%s (路由節點: %s, 數量: %d)",
            clean_puuid[:8] + "...", settings.get_match_region(platform), params["count"]
        )

        match_ids = self.request("GET", url, params=params)
        return match_ids if isinstance(match_ids, list) else []

    def get_match_detail(
        self,
        match_id: str,
        platform: Optional[str] = None,
        use_cache: bool = True,
    ) -> Dict[str, Any]:
        """
        透過比賽 ID 取得該場比賽之完整詳細數據 (包含 participants, teams, timeline 基礎統計等)

        Args:
            match_id: 比賽 ID (例如: 'TW2_12345678' 或 'KR_98765432')
            platform: 伺服器平台代碼 (若未指定，將自 match_id 前綴自動推斷，例如 'TW2' -> sea)
            use_cache: 是否使用記憶體快取 (預設 True)

        Returns:
            Dict[str, Any]: 比賽完整 JSON 資料結構
        """
        clean_match_id = match_id.strip()
        if not clean_match_id:
            raise ValueError("比賽 ID (match_id) 不可為空。")

        # 1. 檢查快取
        if use_cache and self.cache:
            cached_data = self.cache.get(clean_match_id)
            if cached_data is not None:
                return cached_data

        # 2. 自動自 match_id 解析平台前綴 (例如: 'TW2_1234' -> 'tw2')
        inferred_platform = platform
        if not inferred_platform and "_" in clean_match_id:
            prefix = clean_match_id.split("_")[0].lower()
            if prefix in settings.PLATFORM_TO_MATCH_MAP:
                inferred_platform = prefix

        base_url = settings.get_match_base_url(inferred_platform)
        url = f"{base_url}/lol/match/v5/matches/{clean_match_id}"

        logger.info(
            "透過 Match-V5 查詢比賽詳情: %s (路由節點: %s)",
            clean_match_id, settings.get_match_region(inferred_platform)
        )

        match_data = self.request("GET", url)

        # 3. 寫入快取
        if use_cache and self.cache and isinstance(match_data, dict):
            self.cache.set(clean_match_id, match_data)

        return match_data
