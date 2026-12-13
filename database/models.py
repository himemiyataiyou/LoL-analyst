"""
LoL AI Analyst - 資料庫實體模型 (Database Record Models)

定義與 SQLite 資料表對應之結構化 Dataclass 模型，
作為 Repository 層與上層業務模組 (Phase 2~4) 之間的標準資料交換格式。
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class UserRecord:
    """應用程式使用者模型 (對應 users 資料表)"""
    user_id: str
    display_name: str
    created_at: str
    updated_at: str


@dataclass
class RiotAccountRecord:
    """綁定之 Riot Games 帳號模型 (對應 riot_accounts 資料表)"""
    account_id: str
    user_id: str
    game_name: str
    tag_line: str
    puuid: str
    region: str
    created_at: str


@dataclass
class MatchRecord:
    """共用對戰原始紀錄模型 (對應 matches 資料表，依 match_id 去重保存)"""
    match_id: str
    game_creation: int
    game_duration: float
    queue_id: int
    game_mode: str
    game_version: str
    raw_data: Dict[str, Any]
    created_at: str


@dataclass
class UserMatchRecord:
    """使用者與對戰之關聯紀錄模型 (對應 user_match_records 資料表)"""
    record_id: str
    user_id: str
    account_id: str
    match_id: str
    puuid: str
    champion_name: str
    position: str
    win: bool
    kills: Optional[int]
    deaths: Optional[int]
    assists: Optional[int]
    normalized_data: Dict[str, Any]
    created_at: str


@dataclass
class AIAnalysisRecord:
    """AI 戰術分析結果紀錄模型 (對應 ai_analyses 資料表)"""
    analysis_id: str
    user_id: str
    analysis_type: str  # 'single_match' or 'multi_match'
    analysis_result: Dict[str, Any]
    model_name: str
    created_at: str
    account_id: Optional[str] = None
    match_id: Optional[str] = None
    match_ids: List[str] = field(default_factory=list)
