"""
LoL AI Analyst - 數據清洗、正規化與重要特徵提取模組 (Analysis Package)

提供：
- 數據模型：NormalizedMatch, NormalizedParticipant, MatchStatistics, MultiMatchStatistics, ChampionSummary, PositionSummary
- 資料正規化器：MatchNormalizer
- 佇列過濾與模式識別：filter_ranked_solo_duo, is_ranked_solo_duo, get_queue_name, QUEUE_RANKED_SOLO_DUO
- 統計計算器：MatchCalculator
- 專屬例外：AnalysisError, InvalidMatchDataError, ParticipantNotFoundError
"""

from analysis.exceptions import (
    AnalysisError,
    InvalidMatchDataError,
    ParticipantNotFoundError,
)
from analysis.filters import (
    QUEUE_ARAM,
    QUEUE_ARENA,
    QUEUE_NORMAL_BLIND,
    QUEUE_NORMAL_DRAFT,
    QUEUE_QUICKPLAY,
    QUEUE_RANKED_FLEX,
    QUEUE_RANKED_SOLO_DUO,
    QUEUE_SWIFTPLAY,
    filter_ranked_solo_duo,
    get_queue_name,
    is_ranked_solo_duo,
    is_remake,
)
from analysis.models import (
    ChampionSummary,
    MatchStatistics,
    MultiMatchStatistics,
    NormalizedMatch,
    NormalizedParticipant,
    PositionSummary,
)
from analysis.normalizer import MatchNormalizer
from analysis.calculator import MatchCalculator

__all__ = [
    "AnalysisError",
    "InvalidMatchDataError",
    "ParticipantNotFoundError",
    "NormalizedMatch",
    "NormalizedParticipant",
    "MatchStatistics",
    "MultiMatchStatistics",
    "ChampionSummary",
    "PositionSummary",
    "MatchNormalizer",
    "MatchCalculator",
    "QUEUE_RANKED_SOLO_DUO",
    "QUEUE_RANKED_FLEX",
    "QUEUE_NORMAL_DRAFT",
    "QUEUE_NORMAL_BLIND",
    "QUEUE_ARAM",
    "QUEUE_SWIFTPLAY",
    "QUEUE_QUICKPLAY",
    "QUEUE_ARENA",
    "is_ranked_solo_duo",
    "filter_ranked_solo_duo",
    "get_queue_name",
    "is_remake",
]
