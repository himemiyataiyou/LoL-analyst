"""
LoL AI Analyst - LLM 模組自訂例外類別 (LLM Exceptions)

定義與 GroqCloud API 呼叫、模型解析、資料充足性及結構驗證相關之例外類別。
遵循原則：
- 錯誤訊息清晰明瞭，方便後續 UI 呈現
- 嚴格禁止在例外訊息或字串中洩漏真實 API Key
"""

from typing import Optional


class LLMError(Exception):
    """LLM 模組基礎例外"""
    pass


class GroqApiError(LLMError):
    """Groq API 呼叫基礎例外"""

    def __init__(
        self,
        message: str,
        status_code: Optional[int] = None,
        response_text: Optional[str] = None,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.response_text = response_text

    def __str__(self) -> str:
        base = super().__str__()
        if self.status_code:
            return f"[{self.status_code}] {base}"
        return base


class GroqAuthenticationError(GroqApiError):
    """Groq API 認證失敗 (HTTP 401 / 403)"""
    pass


class GroqRateLimitError(GroqApiError):
    """Groq API 觸發速率限制 (HTTP 429)"""

    def __init__(
        self,
        message: str,
        retry_after: Optional[float] = None,
        status_code: Optional[int] = 429,
        response_text: Optional[str] = None,
    ):
        super().__init__(message, status_code=status_code, response_text=response_text)
        self.retry_after = retry_after


class GroqServerError(GroqApiError):
    """Groq API 伺服器端錯誤 (HTTP 5xx)"""
    pass


class GroqTimeoutError(GroqApiError):
    """Groq API 請求逾時"""
    pass


class GroqConnectionError(GroqApiError):
    """Groq API 網路連線或 DNS 解析失敗"""
    pass


class GroqModelError(GroqApiError):
    """Groq 模型不存在、已退役或未開放使用 (HTTP 404 等)"""
    pass


class LLMDataInsufficientError(LLMError):
    """輸入之對戰或統計資料為空，不足以進行 AI 分析"""
    pass


class LLMOutputValidationError(LLMError):
    """LLM 回傳之輸出格式不符合預期、缺少必要欄位或非有效 JSON"""
    pass
