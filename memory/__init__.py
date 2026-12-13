"""
LoL AI Analyst - 持久化 AI 長期記憶模組 (Memory Package)

Phase 6: Persistent AI Long-term Memory
提供玩家專屬長期記憶資料模型、SQLite 隔離存取層與記憶建立/更新/管理服務。
"""

from memory.exceptions import (
    GoalNotFoundError,
    MemoryError,
    MemoryNotFoundError,
    MemoryUpdateError,
    MemoryValidationError,
)
from memory.models import (
    ImprovementGoal,
    MemoryUpdateHistory,
    PerformanceMemory,
    PlayerMemoryBundle,
    PlayerMemoryProfile,
    VALID_CONFIDENCE_LEVELS,
    VALID_GOAL_STATUSES,
)
from memory.repository import MemoryRepository
from memory.service import PlayerMemoryService, determine_confidence_level

__all__ = [
    "PlayerMemoryService",
    "MemoryRepository",
    "determine_confidence_level",
    "PlayerMemoryProfile",
    "PerformanceMemory",
    "ImprovementGoal",
    "MemoryUpdateHistory",
    "PlayerMemoryBundle",
    "VALID_CONFIDENCE_LEVELS",
    "VALID_GOAL_STATUSES",
    "MemoryError",
    "MemoryNotFoundError",
    "GoalNotFoundError",
    "MemoryUpdateError",
    "MemoryValidationError",
]
