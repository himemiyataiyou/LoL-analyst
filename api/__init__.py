"""
Riot Games API 串接模組 (API Package)

提供 Account-V1、Match-V5 客戶端、記憶體快取與例外處理類別。
"""

from api.base_client import BaseRiotClient
from api.account_v1 import AccountV1Client
from api.match_v5 import MatchV5Client
from api.cache import MatchCache, default_match_cache
from api.exceptions import (
    RiotApiError,
    RiotAuthenticationError,
    RiotNotFoundError,
    RiotRateLimitError,
    RiotServerError,
    RiotTimeoutError,
)

__all__ = [
    "BaseRiotClient",
    "AccountV1Client",
    "MatchV5Client",
    "MatchCache",
    "default_match_cache",
    "RiotApiError",
    "RiotAuthenticationError",
    "RiotNotFoundError",
    "RiotRateLimitError",
    "RiotServerError",
    "RiotTimeoutError",
]
