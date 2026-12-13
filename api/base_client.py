"""
LoL AI Analyst - Riot Games API 基礎客戶端模組

提供所有 Riot API 模組共用之 HTTP 底層邏輯：
- 安全使用 X-Riot-Token Header 傳遞 API Key
- 內建 Request Timeout
- 完整狀態碼解析 (401, 403, 404, 429, 5xx)
- 遇到 429 時嚴格遵守 Retry-After 標頭
- 指數退避 (Exponential Backoff) 重試機制
- 絕不在日誌中輸出 API Key
"""

import time
from typing import Any, Dict, Optional
import requests
from config.settings import settings
from utils.logger import get_logger
from api.exceptions import (
    RiotApiError,
    RiotAuthenticationError,
    RiotNotFoundError,
    RiotRateLimitError,
    RiotServerError,
    RiotTimeoutError,
)

logger = get_logger(__name__)


class BaseRiotClient:
    """Riot Games API 基礎抽象客戶端"""

    def __init__(
        self,
        api_key: Optional[str] = None,
        timeout: Optional[int] = None,
        max_retries: Optional[int] = None,
        backoff_factor: Optional[float] = None,
        session: Optional[requests.Session] = None,
    ):
        """
        初始化基礎客戶端

        Args:
            api_key: 可選的自訂 API Key，預設自 settings.RIOT_API_KEY 讀取
            timeout: 請求逾時秒數，預設自 settings.RIOT_REQUEST_TIMEOUT 讀取
            max_retries: 最大重試次數，預設自 settings.RIOT_MAX_RETRIES 讀取
            backoff_factor: 指數退避底數，預設自 settings.RIOT_BACKOFF_FACTOR 讀取
            session: 可自訂的 requests.Session，便於測試注入 mock
        """
        self._api_key = (api_key or settings.RIOT_API_KEY).strip()
        self.timeout = timeout or settings.RIOT_REQUEST_TIMEOUT
        self.max_retries = max_retries or settings.RIOT_MAX_RETRIES
        self.backoff_factor = backoff_factor or settings.RIOT_BACKOFF_FACTOR
        self._session = session or requests.Session()

    def _get_headers(self) -> Dict[str, str]:
        """建立帶有 X-Riot-Token 的安全標頭"""
        if not self._api_key:
            raise RiotAuthenticationError(
                "未設定 Riot API Key。請於 .env 檔案中配置 RIOT_API_KEY。"
            )
        return {
            "X-Riot-Token": self._api_key,
            "Accept": "application/json",
            "User-Agent": f"LoL-AI-Analyst/{settings.APP_VERSION}",
        }

    def request(
        self,
        method: str,
        url: str,
        params: Optional[Dict[str, Any]] = None,
    ) -> Any:
        """
        發送 HTTP 請求至 Riot API，包含重試、退避與錯誤處理邏輯

        Args:
            method: HTTP 方法 (GET, POST 等)
            url: 完整端點 URL
            params: 查詢參數

        Returns:
            Any: 解析後的 JSON 回應資料
        """
        headers = self._get_headers()
        attempt = 0

        while attempt <= self.max_retries:
            try:
                logger.debug("發送 API 請求: %s %s, params=%s (第 %d 次嘗試)", method, url, params, attempt + 1)
                response = self._session.request(
                    method=method,
                    url=url,
                    headers=headers,
                    params=params,
                    timeout=self.timeout,
                )

                # 成功回應 (200 OK)
                if response.status_code == 200:
                    return response.json()

                # 處理 404 Not Found (不重試，直接拋出)
                if response.status_code == 404:
                    logger.warning("Riot API 資源未找到 (404): %s", url)
                    raise RiotNotFoundError(
                        message=f"指定的召喚師或比賽資料不存在 (URL: {url})",
                        status_code=404,
                        response_body=response.text,
                    )

                # 處理 401 / 403 憑證錯誤 (不重試，直接拋出)
                if response.status_code in (401, 403):
                    logger.error("Riot API 認證失敗 (%d): 請檢查 API Key 是否有效或過期。", response.status_code)
                    raise RiotAuthenticationError(
                        message=f"Riot API 認證失敗 ({response.status_code})。請確認 RIOT_API_KEY 是否有效或已過期。",
                        status_code=response.status_code,
                        response_body=response.text,
                    )

                # 處理 429 Rate Limit Exceeded
                if response.status_code == 429:
                    retry_after_header = response.headers.get("Retry-After")
                    retry_after = int(retry_after_header) if retry_after_header and retry_after_header.isdigit() else None
                    
                    # 計算應等待的時間：優先遵守 Retry-After
                    wait_seconds = retry_after if retry_after is not None else (self.backoff_factor * (2 ** attempt))
                    
                    logger.warning(
                        "觸發 Riot API 速率限制 (429)。Retry-After=%s 秒，將等待 %.1f 秒後重試 (第 %d/%d 次)",
                        retry_after, wait_seconds, attempt + 1, self.max_retries
                    )

                    if attempt < self.max_retries:
                        time.sleep(wait_seconds)
                        attempt += 1
                        continue
                    else:
                        raise RiotRateLimitError(
                            message=f"已達最大重試次數，Riot API 速率限制無法解除 (429)。",
                            status_code=429,
                            retry_after=retry_after,
                            response_body=response.text,
                        )

                # 處理 5xx 伺服器錯誤 (進行指數退避重試)
                if 500 <= response.status_code < 600:
                    wait_seconds = self.backoff_factor * (2 ** attempt)
                    logger.warning(
                        "Riot API 伺服器端錯誤 (%d)。將等待 %.1f 秒後重試 (第 %d/%d 次)",
                        response.status_code, wait_seconds, attempt + 1, self.max_retries
                    )
                    if attempt < self.max_retries:
                        time.sleep(wait_seconds)
                        attempt += 1
                        continue
                    else:
                        raise RiotServerError(
                            message=f"Riot 伺服器持續回傳錯誤代碼 {response.status_code}。",
                            status_code=response.status_code,
                            response_body=response.text,
                        )

                # 其他非預期 HTTP 錯誤
                raise RiotApiError(
                    message=f"Riot API 回傳未預期之狀態碼 {response.status_code}。",
                    status_code=response.status_code,
                    response_body=response.text,
                )

            except requests.Timeout as e:
                wait_seconds = self.backoff_factor * (2 ** attempt)
                logger.warning("Riot API 請求逾時 (%ds)。等待 %.1f 秒後重試...", self.timeout, wait_seconds)
                if attempt < self.max_retries:
                    time.sleep(wait_seconds)
                    attempt += 1
                    continue
                raise RiotTimeoutError(f"Riot API 請求逾時超過限制 ({self.timeout}s)：{str(e)}") from e

            except requests.RequestException as e:
                # 若為自訂例外則向上傳遞
                if isinstance(e, (RiotApiError,)):
                    raise
                logger.error("Riot API 連線異常: %s", str(e))
                raise RiotApiError(f"網路連線異常：{str(e)}") from e
