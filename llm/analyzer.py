"""
LoL AI Analyst - 戰術分析整合器 (Match Analyzer)

整合 Phase 3 統計指標、Prompt 建構器與 GroqClient，
提供單場對戰與多場綜合趨勢之結構化 AI 戰術分析。
"""

import json
import re
from typing import Any, Dict, List, Optional, Union

from analysis.calculator import MatchCalculator
from analysis.models import MatchStatistics, MultiMatchStatistics, NormalizedMatch
from utils.logger import get_logger
from llm.exceptions import LLMDataInsufficientError, LLMOutputValidationError
from llm.groq_client import GroqClient
from llm.prompts import build_multi_match_prompt, build_single_match_prompt
from llm.schemas import MultiMatchAnalysis, SingleMatchAnalysis

logger = get_logger(__name__)


def _extract_json_from_text(text: str) -> Dict[str, Any]:
    """
    從模型回傳之文字中安全提取並解析 JSON 物件
    
    支援：
    1. 純 JSON 字串
    2. 含有 ```json ... ``` 的 Markdown 程式碼區塊
    3. 含有前後廢話字串但包含有效 { ... } 物件的文字
    """
    if not text or not text.strip():
        raise LLMOutputValidationError("模型回傳內容為空字串，無法解析為 JSON。")

    cleaned = text.strip()

    # 1. 嘗試直接解析
    try:
        data = json.loads(cleaned)
        if isinstance(data, dict):
            return data
    except Exception:
        pass

    # 2. 移除 markdown code block (```json ... ``` 或 ``` ... ```)
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
        try:
            data = json.loads(cleaned.strip())
            if isinstance(data, dict):
                return data
        except Exception:
            pass

    # 3. 嘗試以正規表示式搜尋最外層的 { ... }
    match = re.search(r"(\{.*\})", cleaned, flags=re.DOTALL)
    if match:
        candidate = match.group(1).strip()
        try:
            data = json.loads(candidate)
            if isinstance(data, dict):
                return data
        except Exception as e:
            raise LLMOutputValidationError(f"找到 JSON 區塊但解析失敗: {str(e)}") from e

    raise LLMOutputValidationError(
        f"無法將模型回傳內容解析為有效 JSON 字典。前 150 字元: {text[:150]}"
    )


class LoLMatchAnalyzer:
    """英雄聯盟戰術分析器"""

    def __init__(self, client: Optional[GroqClient] = None):
        """
        初始化戰術分析器

        Args:
            client: 可選注入的 GroqClient 實例（未傳入時使用預設配置實例）
        """
        self.client = client or GroqClient()

    def analyze_single_match(
        self,
        match: NormalizedMatch,
        stats: Optional[MatchStatistics] = None,
        temperature: float = 0.2,
        memory_context: Optional[Any] = None,
    ) -> SingleMatchAnalysis:
        """
        執行單場對戰戰術覆盤分析

        Args:
            match: 正規化後的單場對戰物件
            stats: 可選傳入的單場統計物件 (若無則由 MatchCalculator 即時計算)
            temperature: 採樣溫度 (預設 0.2)

        Returns:
            SingleMatchAnalysis: 結構化且通過驗證之單場分析報告

        Raises:
            LLMDataInsufficientError: 輸入資料不合法或缺少目標玩家
            LLMOutputValidationError: LLM 輸出無法通過 Schema 驗證
            GroqApiError: Groq API 通訊相關錯誤
        """
        if not match or not isinstance(match, NormalizedMatch):
            raise LLMDataInsufficientError("無法執行單場分析：提供的 match 物件無效或為空。")

        # 確保單場統計指標存在
        if stats is None:
            stats = MatchCalculator.calculate_single_match(match)

        logger.info(
            "開始執行單場 AI 覆盤分析: MatchID=%s, Champion=%s, Position=%s, Win=%s",
            match.match_id,
            match.player.champion_name,
            match.player.position,
            match.player.win,
        )

        # 整理可選的玩家長期記憶上下文
        mem_dict: Optional[Dict[str, Any]] = None
        if memory_context is not None:
            if hasattr(memory_context, "to_prompt_context"):
                mem_dict = memory_context.to_prompt_context()
            elif isinstance(memory_context, dict):
                mem_dict = memory_context

        # 構建 Prompt
        messages = build_single_match_prompt(match, stats, memory_context=mem_dict)

        # 呼叫 LLM
        response_text = self.client.chat_completion(
            messages=messages,
            temperature=temperature,
            json_mode=True,
        )

        # 解析與驗證 JSON
        parsed_data = _extract_json_from_text(response_text)

        # 驗證並建立 Schema 物件
        analysis = SingleMatchAnalysis.from_dict(
            data=parsed_data,
            fallback_match_id=match.match_id,
            fallback_champion=match.player.champion_name,
            fallback_position=match.player.position,
            fallback_win=match.player.win,
        )

        if analysis.grounding_warnings:
            logger.warning("單場分析偵測到可信度審計警語 (MatchID=%s): %s", match.match_id, analysis.grounding_warnings)

        logger.info("單場 AI 覆盤分析完成: MatchID=%s", match.match_id)
        return analysis

    def analyze_multi_match(
        self,
        target: Union[List[NormalizedMatch], MultiMatchStatistics],
        queue_filter: Optional[int] = None,
        temperature: float = 0.2,
        memory_context: Optional[Any] = None,
    ) -> MultiMatchAnalysis:
        """
        執行多場比賽綜合趨勢分析

        Args:
            target: 多場對戰清單 (List[NormalizedMatch]) 或已聚合之 MultiMatchStatistics 物件
            queue_filter: 佇列篩選條件 (預設 None 不篩選；若要鎖定 Solo/Duo 請傳入 420)
            temperature: 採樣溫度 (預設 0.2)

        Returns:
            MultiMatchAnalysis: 結構化且通過驗證之多場分析報告

        Raises:
            LLMDataInsufficientError: 比賽場數為 0 或有效樣本為空
            LLMOutputValidationError: LLM 輸出無法通過 Schema 驗證
            GroqApiError: Groq API 通訊相關錯誤
        """
        # 1. 取得或計算多場統計
        if isinstance(target, MultiMatchStatistics):
            multi_stats = target
        elif isinstance(target, list):
            if len(target) == 0:
                raise LLMDataInsufficientError("無法執行多場分析：提供的比賽清單為空。")
            multi_stats = MatchCalculator.calculate_multi_match(target, queue_filter=queue_filter)
        else:
            raise LLMDataInsufficientError("無法執行多場分析：目標型別不支援，預期為對戰清單或 MultiMatchStatistics。")

        if multi_stats.total_matches == 0:
            raise LLMDataInsufficientError(
                f"無法執行多場分析：有效比賽場數為 0 (可能全數被 queue_filter={queue_filter} 篩除)。"
            )

        logger.info(
            "開始執行多場 AI 趨勢分析: 總場數=%d, 勝率=%.1f%%, overall_kda=%s, match_average_kda=%s",
            multi_stats.total_matches,
            multi_stats.win_rate,
            multi_stats.overall_kda,
            multi_stats.match_average_kda,
        )

        # 整理可選的玩家長期記憶上下文
        mem_dict: Optional[Dict[str, Any]] = None
        if memory_context is not None:
            if hasattr(memory_context, "to_prompt_context"):
                mem_dict = memory_context.to_prompt_context()
            elif isinstance(memory_context, dict):
                mem_dict = memory_context

        # 構建 Prompt
        messages = build_multi_match_prompt(multi_stats, memory_context=mem_dict)

        # 呼叫 LLM
        response_text = self.client.chat_completion(
            messages=messages,
            temperature=temperature,
            json_mode=True,
        )

        # 解析與驗證 JSON
        parsed_data = _extract_json_from_text(response_text)

        # 驗證並建立 Schema 物件
        analysis = MultiMatchAnalysis.from_dict(
            data=parsed_data,
            fallback_total_matches=multi_stats.total_matches,
            fallback_win_rate=multi_stats.win_rate,
            fallback_overall_kda=multi_stats.overall_kda,
            fallback_match_average_kda=multi_stats.match_average_kda,
        )

        if analysis.grounding_warnings:
            logger.warning("多場分析偵測到可信度審計警語: %s", analysis.grounding_warnings)

        logger.info("多場 AI 趨勢分析完成: 總場數=%d", multi_stats.total_matches)
        return analysis
