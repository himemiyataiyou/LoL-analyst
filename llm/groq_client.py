"""
LoL AI Analyst - GroqCloud LLM 客戶端 (Groq Client)

負責與 GroqCloud API (OpenAI 相容端點) 進行 HTTP 通訊。
具備：
- 從 settings 讀取金鑰與模型設定
- 嚴格的敏感金鑰保護，禁止在日誌中洩漏 API Key
- 超時控制 (Timeout)、指數退避與 429 Retry-After 速率限制處理
- 統一且層次分明的例外處理機制
"""

import time
from typing import Any, Dict, List, Optional
import requests

from config.settings import settings
from utils.logger import get_logger
from llm.exceptions import (
    GroqApiError,
    GroqAuthenticationError,
    GroqConnectionError,
    GroqModelError,
    GroqRateLimitError,
    GroqServerError,
    GroqTimeoutError,
    LLMOutputValidationError,
)

logger = get_logger(__name__)


class GroqClient:
    """GroqCloud API 統一客戶端"""

    GROQ_API_URL: str = "https://api.groq.com/openai/v1/chat/completions"

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        timeout: float = 30.0,
        max_retries: int = 2,
        backoff_factor: float = 1.5,
        session: Optional[requests.Session] = None,
    ):
        """
        初始化 Groq 客戶端

        Args:
            api_key: Groq API Key（若未提供則自 settings 讀取）
            model: 模型名稱（若未提供則自 settings 讀取，例如 openai/gpt-oss-120b）
            timeout: 單次請求超時上限（秒）
            max_retries: 429 與 5xx 的重試上限次數
            backoff_factor: 指數退避乘數
            session: 可選注入的 requests.Session 物件（便於單元測試 Mock）
        """
        self.api_key = api_key if api_key is not None else settings.GROQ_API_KEY
        self.model = model if model is not None else settings.GROQ_MODEL
        self.timeout = timeout
        self.max_retries = max_retries
        self.backoff_factor = backoff_factor
        self.session = session or requests.Session()

    @property
    def is_configured(self) -> bool:
        """檢查 API Key 是否有效配置"""
        return bool(
            self.api_key
            and not self.api_key.startswith("gsk_your-")
            and len(self.api_key) > 10
        )

    def chat_completion(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.2,
        max_tokens: int = 2048,
        json_mode: bool = True,
    ) -> str:
        """
        發送對話完成請求並取得 LLM 文字回應

        Args:
            messages: 對話訊息清單 (包含 system 與 user role)
            temperature: 採樣溫度 (預設 0.2 偏向保守穩定)
            max_tokens: 最大生成 Token 數
            json_mode: 是否強制啟用 Groq 結構化 JSON 輸出模式

        Returns:
            str: 模型回傳之字串 (若為 json_mode 則為 JSON 字串)

        Raises:
            GroqAuthenticationError: API Key 未設定或無效
            GroqRateLimitError: 超過速率限制且重試耗盡
            GroqServerError: 伺服器端錯誤且重試耗盡
            GroqTimeoutError: 請求超時
            GroqConnectionError: 網路連線或 DNS 解析失敗
            GroqModelError: 模型不存在或已退役
            LLMOutputValidationError: 模型回傳空內容或無效回應
        """
        if not self.is_configured:
            raise GroqAuthenticationError(
                "Groq API Key 未設定或無效。請確認本機 .env 檔案中已正確配置 GROQ_API_KEY。"
            )

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "User-Agent": f"LoL-AI-Analyst/{settings.APP_VERSION}",
        }

        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": float(temperature),
            "max_tokens": int(max_tokens),
        }

        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        attempt = 0
        while attempt <= self.max_retries:
            attempt += 1
            masked_key = settings.mask_key(self.api_key)
            logger.info(
                "發送 Groq API 請求 (模型: %s, Key: %s, 嘗試次數: %d/%d, json_mode: %s)",
                self.model,
                masked_key,
                attempt,
                self.max_retries + 1,
                json_mode,
            )

            try:
                response = self.session.post(
                    self.GROQ_API_URL,
                    headers=headers,
                    json=payload,
                    timeout=self.timeout,
                )

                # 處理 200 成功
                if response.status_code == 200:
                    try:
                        resp_json = response.json()
                    except Exception as e:
                        raise LLMOutputValidationError(f"無法解析 Groq API HTTP 回應為 JSON: {str(e)}")

                    choices = resp_json.get("choices")
                    if not choices or not isinstance(choices, list) or len(choices) == 0:
                        raise LLMOutputValidationError("Groq API 回傳成功但 choices 清單為空。")

                    message_dict = choices[0].get("message") or {}
                    content = message_dict.get("content")

                    # 若 model 使用 reasoning 耗盡 token 導致 content 為空
                    if content is None or str(content).strip() == "":
                        reasoning = message_dict.get("reasoning")
                        if reasoning:
                            logger.warning("模型產生了思考鏈 (reasoning) 但最終 content 為空")
                        raise LLMOutputValidationError("Groq 模型回傳之內容為空字串。")

                    logger.info("Groq API 呼叫成功 (HTTP 200, 長度: %d 字元)", len(content))
                    return str(content).strip()

                # 處理 401 / 403 認證失敗 (不重試)
                if response.status_code in (401, 403):
                    logger.error("Groq API 認證失敗 (%d): 請檢查 GROQ_API_KEY 是否有效。", response.status_code)
                    raise GroqAuthenticationError(
                        f"Groq API 認證失敗 ({response.status_code})：請確認 API Key 是否有效或過期。",
                        status_code=response.status_code,
                        response_text=response.text,
                    )

                # 處理 404 模型未找到 (不重試)
                if response.status_code == 404:
                    logger.error("Groq 模型不存在或未開放 (404): %s", self.model)
                    raise GroqModelError(
                        f"指定的 Groq 模型不存在或已退役 (404): '{self.model}'。",
                        status_code=404,
                        response_text=response.text,
                    )

                # 處理 429 速率限制
                if response.status_code == 429:
                    retry_after_str = response.headers.get("Retry-After")
                    retry_after = float(retry_after_str) if retry_after_str else self.backoff_factor * (2 ** (attempt - 1))
                    logger.warning("Groq API 觸發速率限制 (429)。Retry-After: %.1f 秒", retry_after)

                    if attempt <= self.max_retries:
                        time.sleep(retry_after)
                        continue
                    else:
                        raise GroqRateLimitError(
                            "Groq API 速率限制 (429) 超過重試上限，請稍後再試。",
                            retry_after=retry_after,
                            response_text=response.text,
                        )

                # 處理 5xx 伺服器端錯誤
                if 500 <= response.status_code < 600:
                    logger.warning("Groq API 伺服器錯誤 (%d)。", response.status_code)
                    if attempt <= self.max_retries:
                        sleep_time = self.backoff_factor * (2 ** (attempt - 1))
                        time.sleep(sleep_time)
                        continue
                    else:
                        raise GroqServerError(
                            f"Groq 伺服器端錯誤 ({response.status_code})，重試 {self.max_retries} 次後仍失敗。",
                            status_code=response.status_code,
                            response_text=response.text,
                        )

                # 其他非預期 HTTP 錯誤
                raise GroqApiError(
                    f"Groq API 回傳非預期狀態碼 ({response.status_code}): {response.text}",
                    status_code=response.status_code,
                    response_text=response.text,
                )

            except requests.Timeout as e:
                logger.error("Groq API 請求逾時 (超過 %.1f 秒): %s", self.timeout, str(e))
                raise GroqTimeoutError(f"Groq API 請求逾時 (超過 {self.timeout} 秒)。") from e

            except requests.ConnectionError as e:
                logger.error("Groq API 網路連線失敗: %s", str(e))
                raise GroqConnectionError("無法連線至 Groq API 伺服器，請檢查網路連線或 DNS 設定。") from e

        # 理論上不會執行到此
        raise GroqApiError("Groq API 請求超過重試上限。")
