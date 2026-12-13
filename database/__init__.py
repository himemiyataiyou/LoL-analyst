"""
LoL AI Analyst - 資料庫存取與持久化層 (Database Package)

Phase 5: Database and User System
提供 SQLite 連線管理、Schema 初始化、應用程式使用者識別、
多用戶資料隔離與 Phase 2~4 資料持久化 Repository 介面。
"""

from database.connection import DatabaseManager, resolve_sqlite_path
from database.exceptions import (
    DatabaseConnectionError,
    DatabaseError,
    DatabaseIntegrityError,
    DuplicateRecordError,
    RecordNotFoundError,
    UnauthorizedAccessError,
)
from database.models import (
    AIAnalysisRecord,
    MatchRecord,
    RiotAccountRecord,
    UserMatchRecord,
    UserRecord,
)
from database.repositories import (
    AnalysisRepository,
    MatchRepository,
    RiotAccountRepository,
    UserRepository,
)
from database.session import LocalUserSessionManager

__all__ = [
    "DatabaseManager",
    "resolve_sqlite_path",
    "LocalUserSessionManager",
    "UserRepository",
    "RiotAccountRepository",
    "MatchRepository",
    "AnalysisRepository",
    "UserRecord",
    "RiotAccountRecord",
    "MatchRecord",
    "UserMatchRecord",
    "AIAnalysisRecord",
    "DatabaseError",
    "DatabaseConnectionError",
    "RecordNotFoundError",
    "DuplicateRecordError",
    "DatabaseIntegrityError",
    "UnauthorizedAccessError",
]
