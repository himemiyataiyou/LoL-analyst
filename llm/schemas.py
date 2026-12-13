"""
LoL AI Analyst - LLM 分析輸出結構模型 (Analysis Schemas)

定義單場比賽分析 (SingleMatchAnalysis) 與多場比賽分析 (MultiMatchAnalysis) 之結構化資料模型。
提供嚴格的資料驗證、格式標準化與 JSON 序列化功能。

【可信度與幻覺防禦邊界說明】：
1. 結構化事實欄位（如 match_id, win, total_matches, win_rate, overall_kda, match_average_kda）：
   由 Python 統計核心直接計算並於 from_dict() 中強行鎖定，具備 100% 數值可信度。
2. 自然語言文本欄位（如 summary, strengths, weaknesses, key_observations, conclusion）：
   為 LLM 生成之文字分析，主要受 System/User Prompt 約束，並輔以輕量級之未提供基準偵測審計 (audit_grounding_texts)。
   型別系統無法完全杜絕自然語言內部的數字幻覺，因此系統將兩類欄位明確區隔。
"""

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from llm.exceptions import LLMOutputValidationError


# 常見之未提供外部基準斷言詞彙，供輕量級可信度審計使用
_UNGROUNDED_BENCHMARK_PATTERNS = [
    r"一般玩家(?:的)?(?:水準|標準|平均)",
    r"同段位(?:的)?(?:常見|平均|標準|水準)",
    r"中路常見(?:的)?\s*\d+",
    r"高於一般(?:水準|標準)",
    r"低於一般(?:水準|標準)",
    r"低於.*常見.*\d+",
    r"高於.*常見.*\d+",
]


def audit_grounding_texts(texts: List[str]) -> List[str]:
    """
    對自然語言輸出執行輕量級可信度審計，偵測是否包含疑似未提供外部基準之斷言。
    若句中同時包含「無法判定/沒有提供/未提供」等免責說明，則視為合規表述不予誤報。
    """
    warnings: List[str] = []
    for text in texts:
        if not text:
            continue
        # 若模型已明確說明「沒有提供/未提供參考基準，無法判定」，則屬合規表述
        if any(k in text for k in ("沒有提供", "未提供", "缺乏外部", "無法單憑")):
            continue
        for pattern in _UNGROUNDED_BENCHMARK_PATTERNS:
            if re.search(pattern, text):
                warnings.append(f"偵測到疑似引用未提供外部基準之表述: 「{text[:60]}...」" if len(text) > 60 else f"偵測到疑似引用未提供外部基準之表述: 「{text}」")
                break
    return warnings


def _clean_string(value: Any, field_name: str, required: bool = True) -> str:
    """清理並驗證字串欄位"""
    if value is None:
        if required:
            raise LLMOutputValidationError(f"輸出缺少必要欄位或欄位為 null: '{field_name}'")
        return ""
    text = str(value).strip()
    if required and not text:
        raise LLMOutputValidationError(f"必要欄位不得為空字串: '{field_name}'")
    return text


def _clean_string_list(value: Any, field_name: str, min_items: int = 0) -> List[str]:
    """清理並驗證字串清單欄位"""
    if value is None:
        items: List[Any] = []
    elif isinstance(value, list):
        items = value
    elif isinstance(value, str):
        # 若 LLM 誤將單一字串傳入列表欄位，安全轉為單項列表
        items = [value] if value.strip() else []
    else:
        items = [str(value)]

    cleaned = [str(item).strip() for item in items if item is not None and str(item).strip()]
    if len(cleaned) < min_items:
        raise LLMOutputValidationError(
            f"欄位 '{field_name}' 包含之項目數量 ({len(cleaned)}) 少於預期最小數量 ({min_items})"
        )
    return cleaned


@dataclass
class SingleMatchAnalysis:
    """單場比賽 AI 分析結果模型"""

    match_id: str
    champion_name: str
    position: str
    win: bool
    summary: str
    strengths: List[str]
    weaknesses: List[str]
    key_observations: List[str]
    recommendations: List[str]
    data_limitations: List[str]
    conclusion: str
    grounding_warnings: List[str] = field(default_factory=list)
    raw_json: Optional[Dict[str, Any]] = field(default=None, repr=False)

    def to_dict(self) -> Dict[str, Any]:
        """序列化為字典物件"""
        return {
            "match_id": self.match_id,
            "champion_name": self.champion_name,
            "position": self.position,
            "win": self.win,
            "summary": self.summary,
            "strengths": self.strengths,
            "weaknesses": self.weaknesses,
            "key_observations": self.key_observations,
            "recommendations": self.recommendations,
            "data_limitations": self.data_limitations,
            "conclusion": self.conclusion,
            "grounding_warnings": self.grounding_warnings,
        }

    @classmethod
    def from_dict(
        cls,
        data: Dict[str, Any],
        fallback_match_id: str = "UNKNOWN",
        fallback_champion: str = "Unknown",
        fallback_position: str = "UNKNOWN",
        fallback_win: bool = False,
    ) -> "SingleMatchAnalysis":
        """
        從 LLM 回傳之字典建立並嚴格驗證 SingleMatchAnalysis 實例
        
        Raises:
            LLMOutputValidationError: 欄位格式不合法或缺少關鍵分析欄位
        """
        if not isinstance(data, dict):
            raise LLMOutputValidationError("LLM 回傳之分析結果必須為 JSON 字典物件。")

        # 基礎環境欄位（若有提供已知對戰事實則嚴格鎖定，防止 LLM 幻覺竄改）
        match_id = fallback_match_id if fallback_match_id != "UNKNOWN" else str(data.get("match_id") or "UNKNOWN").strip()
        champion_name = fallback_champion if fallback_champion != "Unknown" else str(data.get("champion_name") or "Unknown").strip()
        position = fallback_position if fallback_position != "UNKNOWN" else str(data.get("position") or "UNKNOWN").strip()
        win = fallback_win if fallback_match_id != "UNKNOWN" else bool(data.get("win", False))

        # 核心 AI 分析欄位驗證
        summary = _clean_string(data.get("summary"), "summary", required=True)
        strengths = _clean_string_list(data.get("strengths"), "strengths", min_items=1)
        weaknesses = _clean_string_list(data.get("weaknesses"), "weaknesses", min_items=1)
        key_observations = _clean_string_list(data.get("key_observations"), "key_observations", min_items=1)
        recommendations = _clean_string_list(data.get("recommendations"), "recommendations", min_items=1)
        data_limitations = _clean_string_list(data.get("data_limitations"), "data_limitations", min_items=0)
        conclusion = _clean_string(data.get("conclusion"), "conclusion", required=True)

        # 執行自然語言欄位之輕量級可信度審計
        texts_to_audit = [summary, conclusion] + strengths + weaknesses + key_observations
        grounding_warnings = audit_grounding_texts(texts_to_audit)

        return cls(
            match_id=match_id,
            champion_name=champion_name,
            position=position,
            win=win,
            summary=summary,
            strengths=strengths,
            weaknesses=weaknesses,
            key_observations=key_observations,
            recommendations=recommendations,
            data_limitations=data_limitations,
            conclusion=conclusion,
            grounding_warnings=grounding_warnings,
            raw_json=data,
        )


@dataclass
class MultiMatchAnalysis:
    """多場比賽綜合 AI 分析結果模型"""

    total_matches: int
    win_rate: float
    overall_kda: Optional[float]
    match_average_kda: Optional[float]
    summary: str
    strengths: List[str]
    weaknesses: List[str]
    key_observations: List[str]
    champion_insights: List[str]
    position_insights: List[str]
    recommendations: List[str]
    data_limitations: List[str]
    conclusion: str
    grounding_warnings: List[str] = field(default_factory=list)
    raw_json: Optional[Dict[str, Any]] = field(default=None, repr=False)

    def to_dict(self) -> Dict[str, Any]:
        """序列化為字典物件"""
        return {
            "total_matches": self.total_matches,
            "win_rate": self.win_rate,
            "overall_kda": self.overall_kda,
            "match_average_kda": self.match_average_kda,
            "summary": self.summary,
            "strengths": self.strengths,
            "weaknesses": self.weaknesses,
            "key_observations": self.key_observations,
            "champion_insights": self.champion_insights,
            "position_insights": self.position_insights,
            "recommendations": self.recommendations,
            "data_limitations": self.data_limitations,
            "conclusion": self.conclusion,
            "grounding_warnings": self.grounding_warnings,
        }

    @classmethod
    def from_dict(
        cls,
        data: Dict[str, Any],
        fallback_total_matches: int = 0,
        fallback_win_rate: float = 0.0,
        fallback_overall_kda: Optional[float] = None,
        fallback_match_average_kda: Optional[float] = None,
    ) -> "MultiMatchAnalysis":
        """
        從 LLM 回傳之字典建立並嚴格驗證 MultiMatchAnalysis 實例
        
        Raises:
            LLMOutputValidationError: 欄位格式不合法或缺少關鍵分析欄位
        """
        if not isinstance(data, dict):
            raise LLMOutputValidationError("LLM 回傳之多場分析結果必須為 JSON 字典物件。")

        # 數值環境資訊（強制使用 Python 已計算之精準事實，避免 LLM 幻覺竄改）
        if fallback_total_matches > 0:
            total_matches = fallback_total_matches
            win_rate = fallback_win_rate
            overall_kda = fallback_overall_kda
            match_avg_kda = fallback_match_average_kda
        else:
            try:
                total_matches = int(data.get("total_matches", 0))
            except (ValueError, TypeError):
                total_matches = 0

            try:
                win_rate = float(data.get("win_rate", 0.0))
            except (ValueError, TypeError):
                win_rate = 0.0

            overall_kda_raw = data.get("overall_kda")
            overall_kda = float(overall_kda_raw) if overall_kda_raw is not None else None

            match_avg_kda_raw = data.get("match_average_kda")
            match_avg_kda = float(match_avg_kda_raw) if match_avg_kda_raw is not None else None

        # 核心 AI 分析欄位驗證
        summary = _clean_string(data.get("summary"), "summary", required=True)
        strengths = _clean_string_list(data.get("strengths"), "strengths", min_items=1)
        weaknesses = _clean_string_list(data.get("weaknesses"), "weaknesses", min_items=1)
        key_observations = _clean_string_list(data.get("key_observations"), "key_observations", min_items=1)
        champion_insights = _clean_string_list(data.get("champion_insights"), "champion_insights", min_items=0)
        position_insights = _clean_string_list(data.get("position_insights"), "position_insights", min_items=0)
        recommendations = _clean_string_list(data.get("recommendations"), "recommendations", min_items=1)
        data_limitations = _clean_string_list(data.get("data_limitations"), "data_limitations", min_items=0)
        conclusion = _clean_string(data.get("conclusion"), "conclusion", required=True)

        # 執行自然語言欄位之輕量級可信度審計
        texts_to_audit = [summary, conclusion] + strengths + weaknesses + key_observations + champion_insights + position_insights
        grounding_warnings = audit_grounding_texts(texts_to_audit)

        return cls(
            total_matches=total_matches,
            win_rate=win_rate,
            overall_kda=overall_kda,
            match_average_kda=match_avg_kda,
            summary=summary,
            strengths=strengths,
            weaknesses=weaknesses,
            key_observations=key_observations,
            champion_insights=champion_insights,
            position_insights=position_insights,
            recommendations=recommendations,
            data_limitations=data_limitations,
            conclusion=conclusion,
            grounding_warnings=grounding_warnings,
            raw_json=data,
        )
