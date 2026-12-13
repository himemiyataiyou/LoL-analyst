"""
LoL AI Analyst - 資料庫模組自訂例外類別 (Database Exceptions)

定義資料存取、外鍵約束、重複寫入、權限隔離與查無資料等資料庫專屬例外。
"""


class DatabaseError(Exception):
    """資料庫基礎例外類別"""
    pass


class DatabaseConnectionError(DatabaseError):
    """資料庫連線或初始化失敗"""
    pass


class RecordNotFoundError(DatabaseError):
    """查無指定之資料紀錄"""
    pass


class DuplicateRecordError(DatabaseError):
    """違反唯一性約束 (Unique Constraint)，資料已存在"""
    pass


class DatabaseIntegrityError(DatabaseError):
    """違反資料庫完整性或外鍵約束 (Foreign Key Constraint)"""
    pass


class UnauthorizedAccessError(DatabaseError):
    """未經授權之跨使用者資料存取或修改嘗試"""
    pass
