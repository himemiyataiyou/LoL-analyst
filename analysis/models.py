"""
LoL AI Analyst - 數據結構與分析資料模型 (Data Models)

定義正規化比賽資料 (NormalizedMatch)、單場統計 (MatchStatistics) 與多場聚合統計 (MultiMatchStatistics)。
支援明確區分真實數值 0 與缺失值 None，提供有效樣本數與資料品質追蹤。
所有模型均提供 to_dict() 方法，便於序列化為 JSON (缺失值自動映射為 null) 供後續 Phase 4 LLM 提示詞與 UI 使用。
"""

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class NormalizedParticipant:
    """單場比賽中目標玩家之正規化數據"""
    # 核心識別資訊
    puuid: str
    game_name: str
    tag_line: str
    champion_id: int
    champion_name: str
    team_id: int  # 100 為藍方，200 為紅方
    position: str  # TOP, JUNGLE, MIDDLE, BOTTOM, UTILITY, UNKNOWN
    win: bool

    # 戰鬥與 KDA 欄位 (若 API 缺失則為 None，真實 0 嚴格保留為 0)
    kills: Optional[int] = None
    deaths: Optional[int] = None
    assists: Optional[int] = None

    # 可選非必要資訊（缺失時保留為 None，不可誤將 None 視為真實的 0）
    role: Optional[str] = None
    lane: Optional[str] = None
    total_damage_dealt: Optional[int] = None
    total_damage_to_champions: Optional[int] = None
    damage_taken: Optional[int] = None
    gold_earned: Optional[int] = None
    gold_spent: Optional[int] = None
    total_minions_killed: Optional[int] = None
    neutral_minions_killed: Optional[int] = None
    cs: Optional[int] = None  # 總吃兵數 (若組成欄位任一缺失則為 None)
    vision_score: Optional[int] = None
    wards_placed: Optional[int] = None
    wards_killed: Optional[int] = None
    vision_wards_bought: Optional[int] = None
    champ_level: Optional[int] = None
    items: List[int] = field(default_factory=list)
    summoner1_id: Optional[int] = None
    summoner2_id: Optional[int] = None

    # 資料品質異常標記
    data_quality_issues: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """轉為字典格式，保留 None 值以利 JSON 序列化為 null"""
        return asdict(self)


@dataclass
class NormalizedMatch:
    """正規化後之單場比賽完整紀錄 (含環境資訊與目標玩家數據)"""
    match_id: str
    game_mode: str
    game_type: str
    queue_id: int
    queue_name: str
    is_ranked_solo: bool
    game_duration: float  # 秒數
    game_version: str
    game_creation: int  # 時間戳記 (毫秒)
    game_end_timestamp: Optional[int]
    is_remake: bool
    player: NormalizedParticipant

    # 隊伍環境指標 (分母)，若隊伍數值缺失或不可得則為 None
    team_total_kills: Optional[int] = None
    team_total_damage_to_champions: Optional[int] = None

    # 資料品質標記
    data_quality_issues: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """轉為字典格式，保留 None 值以利 JSON 序列化為 null"""
        return asdict(self)


@dataclass
class MatchStatistics:
    """單場比賽關鍵特徵指標計算結果"""
    match_id: str
    queue_name: str
    game_duration_minutes: float
    win: bool
    champion_name: str
    position: str

    # 戰鬥與 KDA (若戰績欄位缺失則 KDA 為 None，真實 0 正常防禦除以零)
    kills: Optional[int] = None
    deaths: Optional[int] = None
    assists: Optional[int] = None
    kda: Optional[float] = None

    # 經濟與發育 (缺失時保留 None)
    cs: Optional[int] = None
    cs_per_minute: Optional[float] = None
    gold_earned: Optional[int] = None
    gold_per_minute: Optional[float] = None

    # 傷害表現 (缺失或分母為 0 時保留 None)
    total_damage_to_champions: Optional[int] = None
    damage_per_minute: Optional[float] = None
    damage_share: Optional[float] = None  # 玩家對英雄傷害 / 隊伍對英雄總傷害 * 100%
    kill_participation: Optional[float] = None  # (玩家擊殺 + 助攻) / 隊伍總擊殺 * 100%

    # 視野表現 (缺失時保留 None)
    vision_score: Optional[int] = None
    wards_placed: Optional[int] = None
    wards_killed: Optional[int] = None
    vision_score_per_minute: Optional[float] = None

    # 資料品質問題清單
    data_quality_issues: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """轉為字典格式，保留 None 值以利 JSON 序列化為 null"""
        return asdict(self)


@dataclass
class ChampionSummary:
    """特定英雄之匯總統計數據"""
    champion_name: str
    total_matches: int
    wins: int
    losses: int
    win_rate: float  # 百分比，例如 60.0
    average_kills: Optional[float] = None
    average_deaths: Optional[float] = None
    average_assists: Optional[float] = None

    # 清楚區分兩種 KDA 指標
    overall_kda: Optional[float] = None  # 整體總計 KDA: (總K + 總A) / max(總D, 1)
    match_average_kda: Optional[float] = None  # 算術平均 KDA: 各場 KDA 之平均值

    # 可選統計 (缺失時為 None)
    average_cs: Optional[float] = None
    average_cs_per_minute: Optional[float] = None
    average_damage: Optional[float] = None

    # 各項指標之有效樣本數
    valid_sample_counts: Dict[str, int] = field(default_factory=dict)

    @property
    def kda(self) -> Optional[float]:
        """向後相容屬性：回傳 overall_kda"""
        return self.overall_kda

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["kda"] = self.kda
        return d


@dataclass
class PositionSummary:
    """特定位置/路線之匯總統計數據"""
    position: str
    total_matches: int
    wins: int
    losses: int
    win_rate: float  # 百分比，例如 55.0
    average_kills: Optional[float] = None
    average_deaths: Optional[float] = None
    average_assists: Optional[float] = None

    # 清楚區分兩種 KDA 指標
    overall_kda: Optional[float] = None  # 整體總計 KDA: (總K + 總A) / max(總D, 1)
    match_average_kda: Optional[float] = None  # 算術平均 KDA: 各場 KDA 之平均值

    # 可選統計 (缺失時為 None)
    average_damage: Optional[float] = None
    average_vision_score: Optional[float] = None

    # 各項指標之有效樣本數
    valid_sample_counts: Dict[str, int] = field(default_factory=dict)

    @property
    def kda(self) -> Optional[float]:
        """向後相容屬性：回傳 overall_kda"""
        return self.overall_kda

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["kda"] = self.kda
        return d


@dataclass
class MultiMatchStatistics:
    """
    多場比賽聚合統計結果 (包含整體平均、英雄分布與位置表現)
    計算平均值時自動排除 None 缺失值，所有數值皆缺失時安全回傳 None，絕不產生偽造的 0。
    提供 valid_sample_counts 標記各指標之有效樣本數。
    """
    total_matches: int
    wins: int
    losses: int
    win_rate: float  # 百分比，例如 52.5
    average_kills: Optional[float] = None
    average_deaths: Optional[float] = None
    average_assists: Optional[float] = None

    # 明確定義兩種不同的 KDA 計算方式：
    # 1. overall_kda: 整體總計 KDA，計算公式為 (所有場次 K + A 總和) / max(所有場次 D 總和, 1)
    # 2. match_average_kda: 每場 KDA 算術平均，計算公式為 sum(各場次 KDA) / 有效場次數
    overall_kda: Optional[float] = None
    match_average_kda: Optional[float] = None

    # 可選平均值 (該欄位在所有場次皆缺失時回傳 None，序列化為 null)
    average_gold_earned: Optional[float] = None
    average_cs: Optional[float] = None
    average_cs_per_minute: Optional[float] = None
    average_damage_to_champions: Optional[float] = None
    average_damage_per_minute: Optional[float] = None
    average_damage_share: Optional[float] = None
    average_kill_participation: Optional[float] = None
    average_vision_score: Optional[float] = None
    average_game_duration_minutes: float = 0.0

    # 分類統計
    champion_summaries: List[ChampionSummary] = field(default_factory=list)
    position_summaries: List[PositionSummary] = field(default_factory=list)

    # 各項數據指標之有效樣本數 (讓後續分析能辨識資料是否完整)
    valid_sample_counts: Dict[str, int] = field(default_factory=dict)

    # 資料信度與樣本評估
    queue_filtered: str = "單雙排積分賽"
    is_sample_sufficient: bool = True
    sample_notice: str = ""

    @property
    def average_kda(self) -> Optional[float]:
        """向後相容屬性：回傳 overall_kda (整體累積 KDA)"""
        return self.overall_kda

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["average_kda"] = self.average_kda
        return d
