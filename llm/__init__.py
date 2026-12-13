"""
LoL AI Analyst - 大型語言模型整合模組 (LLM Integration Package)

Phase 4: GroqCloud LLM Integration
提供：
- GroqClient: 負責 Groq API 連線、超時重試與速率限制管理
- LoLMatchAnalyzer: 負責單場對戰覆盤與多場綜合趨勢 AI 分析
- SingleMatchAnalysis, MultiMatchAnalysis: 結構化輸出驗證模型
- 各式 LLM 與 Groq 專屬自訂例外
"""

from llm.analyzer import LoLMatchAnalyzer
from llm.exceptions import (
    GroqApiError,
    GroqAuthenticationError,
    GroqConnectionError,
    GroqModelError,
    GroqRateLimitError,
    GroqServerError,
    GroqTimeoutError,
    LLMDataInsufficientError,
    LLMError,
    LLMOutputValidationError,
)
from llm.groq_client import GroqClient
from llm.prompts import (
    SYSTEM_PROMPT_ANALYST,
    build_multi_match_prompt,
    build_single_match_prompt,
)
from llm.schemas import MultiMatchAnalysis, SingleMatchAnalysis

__all__ = [
    "GroqClient",
    "LoLMatchAnalyzer",
    "SingleMatchAnalysis",
    "MultiMatchAnalysis",
    "SYSTEM_PROMPT_ANALYST",
    "build_single_match_prompt",
    "build_multi_match_prompt",
    "LLMError",
    "GroqApiError",
    "GroqAuthenticationError",
    "GroqRateLimitError",
    "GroqServerError",
    "GroqTimeoutError",
    "GroqConnectionError",
    "GroqModelError",
    "LLMDataInsufficientError",
    "LLMOutputValidationError",
]
