"""
LoL AI Analyst - 比賽資料記憶體快取模組

已結束之歷史比賽資料具備不可變性 (Immutable)。
透過快取機制避免重複向 Riot Games API 發送相同 match_id 之請求，有效保護 Rate Limit。
"""

import threading
import time
from typing import Any, Dict, Optional
from utils.logger import get_logger

logger = get_logger(__name__)


class MatchCache:
    """線程安全的比賽資料記憶體快取"""

    def __init__(self, max_size: int = 500, ttl_seconds: Optional[int] = 86400):
        """
        Args:
            max_size: 快取最大容量（場次）
            ttl_seconds: 快取過期時間（秒），預設 24 小時。歷史比賽為永久不可變，TTL 僅防禦記憶體過載。
        """
        self._max_size = max_size
        self._ttl_seconds = ttl_seconds
        self._cache: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.Lock()

    def get(self, match_id: str) -> Optional[Dict[str, Any]]:
        """取得快取的比賽資料"""
        with self._lock:
            entry = self._cache.get(match_id)
            if not entry:
                return None

            # 檢查 TTL
            if self._ttl_seconds is not None:
                if time.time() - entry["timestamp"] > self._ttl_seconds:
                    del self._cache[match_id]
                    logger.debug("快取過期剔除: %s", match_id)
                    return None

            logger.debug("快取命中 (Cache Hit): %s", match_id)
            return entry["data"]

    def set(self, match_id: str, data: Dict[str, Any]) -> None:
        """寫入比賽資料至快取"""
        with self._lock:
            # 超出容量時進行簡單的 FIFO 淘汰
            if len(self._cache) >= self._max_size and match_id not in self._cache:
                oldest_key = next(iter(self._cache))
                del self._cache[oldest_key]
                logger.debug("快取容量已滿，淘汰最早項目: %s", oldest_key)

            self._cache[match_id] = {
                "data": data,
                "timestamp": time.time(),
            }
            logger.debug("寫入快取: %s", match_id)

    def contains(self, match_id: str) -> bool:
        """檢查特定比賽是否已在快取中"""
        return self.get(match_id) is not None

    def clear(self) -> None:
        """清空快取"""
        with self._lock:
            self._cache.clear()

    def size(self) -> int:
        """目前快取項目數量"""
        with self._lock:
            return len(self._cache)


# 全域單例比賽快取實例
default_match_cache = MatchCache()
