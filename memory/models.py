"""
LoL AI Analyst - 長期記憶資料模型 (Memory Models)

定義 PlayerMemoryProfile、PerformanceMemory、ImprovementGoal、
MemoryUpdateHistory 與整合封裝 PlayerMemoryBundle。
嚴格區分 Python 統計計算欄位（保留 None，絕不補 0）與 LLM 文字歸納欄位。
"""

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


VALID_CONFIDENCE_LEVELS = ("insufficient_data", "tentative", "confirmed")
VALID_GOAL_STATUSES = ("active", "improving", "achieved", "dismissed")


@dataclass
class PlayerMemoryProfile:
    """玩家長期記憶主檔 (Player Memory Profile)"""
    memory_id: str
    user_id: str
    account_id: Optional[str]
    confidence_level: str  # 'insufficient_data' | 'tentative' | 'confirmed'
    profile_summary: str
    primary_positions: List[str] = field(default_factory=list)
    frequently_played_champions: List[str] = field(default_factory=list)
    strengths: List[str] = field(default_factory=list)
    weaknesses: List[str] = field(default_factory=list)
    processed_match_ids: List[str] = field(default_factory=list)
    updated_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class PerformanceMemory:
    """
    玩家長期統計特徵記憶 (Performance Memory)
    所有數值皆由 Phase 3 Python 計算核心產出，缺失欄位嚴格保留為 None。
    """
    perf_id: str
    memory_id: str
    user_id: str
    total_matches: int
    win_rate: Optional[float] = None
    overall_kda: Optional[float] = None
    match_average_kda: Optional[float] = None
    average_cs_per_min: Optional[float] = None
    average_damage_per_min: Optional[float] = None
    average_vision_score: Optional[float] = None
    champion_statistics: List[Dict[str, Any]] = field(default_factory=list)
    position_statistics: List[Dict[str, Any]] = field(default_factory=list)
    valid_sample_counts: Dict[str, int] = field(default_factory=dict)
    observation_period: str = ""
    updated_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ImprovementGoal:
    """玩家持續改善目標 (Improvement Goal)"""
    goal_id: str
    user_id: str
    goal_description: str
    related_metric: str = ""
    account_id: Optional[str] = None
    source_analysis_id: Optional[str] = None
    status: str = "active"  # 'active' | 'improving' | 'achieved' | 'dismissed'
    evidence_match_count: int = 0
    created_at: str = ""
    updated_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class MemoryUpdateHistory:
    """記憶更新歷史稽核紀錄 (Memory Update History)"""
    history_id: str
    memory_id: str
    user_id: str
    update_reason: str
    used_match_ids: List[str]
    previous_summary: Optional[str]
    new_summary: str
    model_name: Optional[str]
    created_at: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class PlayerMemoryBundle:
    """完整玩家長期記憶讀取包 (供 UI 與 Phase 4 Analyzer 使用)"""
    profile: PlayerMemoryProfile
    performance: Optional[PerformanceMemory]
    goals: List[ImprovementGoal] = field(default_factory=list)
    history: List[MemoryUpdateHistory] = field(default_factory=list)

    def to_prompt_context(self) -> Dict[str, Any]:
        """轉換為精簡且適合傳遞給 Phase 4 LLM Prompt 的歷史記憶上下文"""
        active_goals = [
            {
                "goal": g.goal_description,
                "metric": g.related_metric,
                "status": g.status,
            }
            for g in self.goals
            if g.status in ("active", "improving")
        ]

        perf_dict: Optional[Dict[str, Any]] = None
        if self.performance:
            perf_dict = {
                "total_matches": self.performance.total_matches,
                "win_rate_pct": self.performance.win_rate,
                "overall_kda": self.performance.overall_kda,
                "match_average_kda": self.performance.match_average_kda,
                "average_cs_per_min": self.performance.average_cs_per_min,
                "average_damage_per_min": self.performance.average_damage_per_min,
                "average_vision_score": self.performance.average_vision_score,
                "observation_period": self.performance.observation_period,
            }

        return {
            "confidence_level": self.profile.confidence_level,
            "profile_summary": self.profile.profile_summary,
            "primary_positions": self.profile.primary_positions,
            "frequently_played_champions": self.profile.frequently_played_champions,
            "historical_strengths": self.profile.strengths,
            "historical_weaknesses": self.profile.weaknesses,
            "historical_performance_stats": perf_dict,
            "active_improvement_goals": active_goals,
            "last_updated_at": self.profile.updated_at,
        }
