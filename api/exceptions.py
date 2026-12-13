"""
LoL AI Analyst - Riot API 自訂例外類別模組
"""

from typing import Optional


class RiotApiError(Exception):
    """Riot API 基礎例外"""

    def __init__(self, message: str, status_code: Optional[int] = None, response_body: Optional[str] = None):
        super().__init__(message)
        self.status_code = status_code
        self.response_body = response_body


class RiotAuthenticationError(RiotApiError):
    """401 未授權或 403 金鑰過期/禁止存取"""
    pass


class RiotNotFoundError(RiotApiError):
    """404 資源未找到（召喚師 Riot ID 或比賽 ID 不存在）"""
    pass


class RiotRateLimitError(RiotApiError):
    """429 請求頻率超限"""

    def __init__(self, message: str, status_code: int = 429, retry_after: Optional[int] = None, response_body: Optional[str] = None):
        super().__init__(message, status_code=status_code, response_body=response_body)
        self.retry_after = retry_after


class RiotServerError(RiotApiError):
    """5xx Riot 伺服器端錯誤"""
    pass


class RiotTimeoutError(RiotApiError):
    """請求逾時錯誤"""
    pass
