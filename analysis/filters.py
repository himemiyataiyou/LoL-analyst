"""
LoL AI Analyst - 佇列與比賽篩選模組

提供針對特定遊戲模式（特別是第一版核心範圍 Ranked Solo/Duo）的精確篩選與模式識別機制。
嚴格避免將 Swiftplay、ARAM、一般對戰等模式混入積分賽統計。
"""

from typing import Any, Dict, List, Optional, Union

# 官方 Riot Games 佇列代碼 (Queue IDs)
QUEUE_RANKED_SOLO_DUO = 420  # 召喚峽谷 5v5 單雙排積分賽
QUEUE_RANKED_FLEX = 440      # 召喚峽谷 5v5 彈性積分賽
QUEUE_NORMAL_DRAFT = 400     # 召喚峽谷 5v5 競技選角
QUEUE_NORMAL_BLIND = 430     # 召喚峽谷 5v5 盲選
QUEUE_ARAM = 450             # 咆哮深淵 隨機單中
QUEUE_SWIFTPLAY = 480        # 召喚峽谷 快速對戰 (Swiftplay)
QUEUE_QUICKPLAY = 490        # 召喚峽谷 快速對戰 (Quickplay)
QUEUE_ARENA = 1700           # 競技場 (Arena 2v2v2v2)
QUEUE_BRAWL = 2300           # 大亂鬥 (Brawl)
QUEUE_ARAM_MAYHEM = 2400     # 海克斯大亂鬥 (ARAM: Mayhem)

# 佇列中文對照字典
QUEUE_NAMES_ZH: Dict[int, str] = {
    QUEUE_RANKED_SOLO_DUO: "單雙排積分賽",
    QUEUE_RANKED_FLEX: "彈性積分賽",
    QUEUE_NORMAL_DRAFT: "一般對戰 (競技選角)",
    QUEUE_NORMAL_BLIND: "一般對戰 (盲選)",
    QUEUE_ARAM: "隨機單中 (ARAM)",
    QUEUE_SWIFTPLAY: "快速對戰 (Swiftplay)",
    QUEUE_QUICKPLAY: "快速對戰 (Quickplay)",
    QUEUE_ARENA: "競技場 (Arena)",
    QUEUE_BRAWL: "大亂鬥 (Brawl)",
    QUEUE_ARAM_MAYHEM: "海克斯大亂鬥 (ARAM: Mayhem)",
}


def get_queue_name(queue_id: Optional[int]) -> str:
    """取得佇列代碼對應之繁體中文名稱"""
    if queue_id is None:
        return "未知模式"
    return QUEUE_NAMES_ZH.get(queue_id, f"自訂/特殊模式 (Queue {queue_id})")


def is_ranked_solo_duo(match: Union[Dict[str, Any], Any]) -> bool:
    """
    判斷單場比賽是否為 5v5 單雙排積分賽 (Ranked Solo/Duo, Queue 420)

    Args:
        match: 原始 Match-V5 字典或 NormalizedMatch 物件

    Returns:
        bool: 若為單雙排積分賽回傳 True，否則回傳 False
    """
    queue_id: Optional[int] = None

    if isinstance(match, dict):
        # 原始 Match-V5 結構: info.queueId
        if "info" in match and isinstance(match["info"], dict):
            queue_id = match["info"].get("queueId")
        else:
            queue_id = match.get("queueId") or match.get("queue_id")
    elif hasattr(match, "queue_id"):
        queue_id = getattr(match, "queue_id")

    return queue_id == QUEUE_RANKED_SOLO_DUO


def filter_ranked_solo_duo(matches: List[Any]) -> List[Any]:
    """
    過濾對戰清單，僅保留 Ranked Solo/Duo 比賽

    Args:
        matches: 對戰清單 (包含原始 dict 或 NormalizedMatch 物件)

    Returns:
        List[Any]: 僅包含單雙排積分賽的比賽清單
    """
    if not matches:
        return []
    return [m for m in matches if is_ranked_solo_duo(m)]


def is_remake(game_duration: float, early_surrender: bool = False) -> bool:
    """
    判斷是否為無效局 / 重開局 (Remake)
    通常為遊戲時間小於 5 分鐘 (300 秒) 或標註早期投降
    """
    return early_surrender or (game_duration < 300 and game_duration > 0)
