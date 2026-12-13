"""
LoL AI Analyst - 長期記憶模組自訂例外類別 (Memory Exceptions)
"""

from database.exceptions import DatabaseError


class MemoryError(Exception):
    """AI 長期記憶模組基礎例外"""
    pass


class MemoryNotFoundError(MemoryError):
    """找不到指定使用者之長期記憶資料"""
    pass


class GoalNotFoundError(MemoryError):
    """找不到指定之改善目標"""
    pass


class MemoryUpdateError(MemoryError):
    """更新長期記憶時發生錯誤 (例如 LLM 輸出不合法或目標狀態轉換違規)"""
    pass


class MemoryValidationError(MemoryError):
    """記憶欄位或可信度狀態不合法"""
    pass
