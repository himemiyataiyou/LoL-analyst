"""
LoL AI Analyst - SQLite 資料庫連線與 Schema 初始化管理 (Database Connection)

提供：
- 統一的 SQLite 連線管理與 Context Manager 交易控制 (支援自動 Commit / Rollback)
- 強制啟用 PRAGMA foreign_keys = ON 確保外鍵約束生效
- 支援正式開發路徑 (依 settings.DATABASE_URL) 與測試用暫存檔 / :memory:
"""

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

from config.settings import settings
from utils.logger import get_logger
from database.exceptions import DatabaseConnectionError

logger = get_logger(__name__)


def resolve_sqlite_path(database_url: Optional[str] = None) -> str:
    """將 DATABASE_URL 解析為本機 SQLite 檔案路徑"""
    url = (database_url or settings.DATABASE_URL).strip()
    if url == ":memory:":
        return ":memory:"
    if url.startswith("sqlite:///"):
        raw_path = url[len("sqlite:///"):]
        path_obj = Path(raw_path)
        if not path_obj.is_absolute():
            path_obj = settings.BASE_DIR / path_obj
        path_obj.parent.mkdir(parents=True, exist_ok=True)
        return str(path_obj)
    return url


class DatabaseManager:
    """SQLite 資料庫連線與 Schema 管理器"""

    def __init__(self, db_path: Optional[str] = None):
        """
        初始化資料庫管理器

        Args:
            db_path: SQLite 檔案路徑或 ':memory:'；若為 None 則使用 settings.DATABASE_URL
        """
        self.db_path: str = db_path if db_path is not None else resolve_sqlite_path()
        self._memory_conn: Optional[sqlite3.Connection] = None

    def _create_connection(self) -> sqlite3.Connection:
        """建立並設定 SQLite 連線 (啟用 Row Factory 與 Foreign Keys)"""
        try:
            conn = sqlite3.connect(self.db_path)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON;")
            return conn
        except sqlite3.Error as e:
            logger.error("無法連線至 SQLite 資料庫 (%s): %s", self.db_path, str(e))
            raise DatabaseConnectionError(f"無法連線至資料庫: {str(e)}") from e

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """
        提供交易 Context Manager：
        - 成功結束時自動 commit
        - 發生任何例外時自動 rollback 並重新拋出例外
        """
        if self.db_path == ":memory:":
            if self._memory_conn is None:
                self._memory_conn = self._create_connection()
            conn = self._memory_conn
            should_close = False
        else:
            conn = self._create_connection()
            should_close = True

        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            if should_close:
                conn.close()

    def close(self) -> None:
        """關閉常駐之記憶體連線 (若有)"""
        if self._memory_conn is not None:
            self._memory_conn.close()
            self._memory_conn = None

    def initialize_schema(self) -> None:
        """建立所有 Phase 5 必要資料表與索引 (Idempotent)"""
        schema_sql = """
        -- 1. 應用程式使用者資料表 (與 Riot ID 身分分離)
        CREATE TABLE IF NOT EXISTS users (
            user_id TEXT PRIMARY KEY,
            display_name TEXT NOT NULL DEFAULT 'Summoner',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        -- 2. 使用者綁定之 Riot Games 帳號
        CREATE TABLE IF NOT EXISTS riot_accounts (
            account_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            game_name TEXT NOT NULL,
            tag_line TEXT NOT NULL,
            puuid TEXT NOT NULL,
            region TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE,
            UNIQUE (user_id, puuid)
        );

        -- 3. 共用比賽原始資料表 (依 match_id 去重，不因多使用者查詢而重複保存)
        CREATE TABLE IF NOT EXISTS matches (
            match_id TEXT PRIMARY KEY,
            game_creation INTEGER NOT NULL DEFAULT 0,
            game_duration REAL NOT NULL DEFAULT 0.0,
            queue_id INTEGER NOT NULL DEFAULT 0,
            game_mode TEXT NOT NULL DEFAULT '',
            game_version TEXT NOT NULL DEFAULT '',
            raw_data TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        -- 4. 使用者 / Riot 帳號與比賽關聯紀錄 (保存個人視角之 Phase 3 標準化資料)
        CREATE TABLE IF NOT EXISTS user_match_records (
            record_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            account_id TEXT NOT NULL,
            match_id TEXT NOT NULL,
            puuid TEXT NOT NULL,
            champion_name TEXT NOT NULL DEFAULT '',
            position TEXT NOT NULL DEFAULT 'UNKNOWN',
            win INTEGER NOT NULL DEFAULT 0,
            kills INTEGER,
            deaths INTEGER,
            assists INTEGER,
            normalized_data TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE,
            FOREIGN KEY (account_id) REFERENCES riot_accounts (account_id) ON DELETE CASCADE,
            FOREIGN KEY (match_id) REFERENCES matches (match_id) ON DELETE CASCADE,
            UNIQUE (user_id, account_id, match_id)
        );

        -- 5. AI 分析結果歷史紀錄
        CREATE TABLE IF NOT EXISTS ai_analyses (
            analysis_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            account_id TEXT,
            match_id TEXT,
            match_ids_json TEXT NOT NULL DEFAULT '[]',
            analysis_type TEXT NOT NULL CHECK (analysis_type IN ('single_match', 'multi_match')),
            analysis_result TEXT NOT NULL,
            model_name TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE,
            FOREIGN KEY (account_id) REFERENCES riot_accounts (account_id) ON DELETE SET NULL,
            FOREIGN KEY (match_id) REFERENCES matches (match_id) ON DELETE SET NULL
        );

        -- 6. Phase 6: 玩家 AI 長期記憶主檔 (Player Memory Profile)
        CREATE TABLE IF NOT EXISTS player_memory_profiles (
            memory_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            account_id TEXT,
            account_key TEXT NOT NULL DEFAULT 'ALL',
            confidence_level TEXT NOT NULL CHECK (confidence_level IN ('insufficient_data', 'tentative', 'confirmed')),
            profile_summary TEXT NOT NULL,
            primary_positions TEXT NOT NULL DEFAULT '[]',
            frequently_played_champions TEXT NOT NULL DEFAULT '[]',
            strengths TEXT NOT NULL DEFAULT '[]',
            weaknesses TEXT NOT NULL DEFAULT '[]',
            processed_match_ids TEXT NOT NULL DEFAULT '[]',
            updated_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE,
            FOREIGN KEY (account_id) REFERENCES riot_accounts (account_id) ON DELETE SET NULL,
            UNIQUE (user_id, account_key)
        );

        -- 7. Phase 6: 玩家長期統計特徵記憶 (Performance Memory，數值缺失保留為 NULL)
        CREATE TABLE IF NOT EXISTS performance_memories (
            perf_id TEXT PRIMARY KEY,
            memory_id TEXT NOT NULL UNIQUE,
            user_id TEXT NOT NULL,
            total_matches INTEGER NOT NULL DEFAULT 0,
            win_rate REAL,
            overall_kda REAL,
            match_average_kda REAL,
            average_cs_per_min REAL,
            average_damage_per_min REAL,
            average_vision_score REAL,
            champion_statistics TEXT NOT NULL DEFAULT '[]',
            position_statistics TEXT NOT NULL DEFAULT '[]',
            valid_sample_counts TEXT NOT NULL DEFAULT '{}',
            observation_period TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL,
            FOREIGN KEY (memory_id) REFERENCES player_memory_profiles (memory_id) ON DELETE CASCADE,
            FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE
        );

        -- 8. Phase 6: 玩家改善目標 (Improvement Goals)
        CREATE TABLE IF NOT EXISTS improvement_goals (
            goal_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            account_id TEXT,
            goal_description TEXT NOT NULL,
            related_metric TEXT NOT NULL DEFAULT '',
            source_analysis_id TEXT,
            status TEXT NOT NULL CHECK (status IN ('active', 'improving', 'achieved', 'dismissed')),
            evidence_match_count INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE,
            FOREIGN KEY (account_id) REFERENCES riot_accounts (account_id) ON DELETE SET NULL,
            FOREIGN KEY (source_analysis_id) REFERENCES ai_analyses (analysis_id) ON DELETE SET NULL
        );

        -- 9. Phase 6: 記憶更新歷史紀錄 (Memory Update History)
        CREATE TABLE IF NOT EXISTS memory_update_history (
            history_id TEXT PRIMARY KEY,
            memory_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            update_reason TEXT NOT NULL,
            used_match_ids TEXT NOT NULL DEFAULT '[]',
            previous_summary TEXT,
            new_summary TEXT NOT NULL,
            model_name TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY (memory_id) REFERENCES player_memory_profiles (memory_id) ON DELETE CASCADE,
            FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE
        );

        -- 查詢效能索引
        CREATE INDEX IF NOT EXISTS idx_riot_accounts_user_id ON riot_accounts (user_id);
        CREATE INDEX IF NOT EXISTS idx_user_match_records_user_id ON user_match_records (user_id);
        CREATE INDEX IF NOT EXISTS idx_user_match_records_match_id ON user_match_records (match_id);
        CREATE INDEX IF NOT EXISTS idx_ai_analyses_user_id ON ai_analyses (user_id);
        CREATE INDEX IF NOT EXISTS idx_memory_profiles_user_id ON player_memory_profiles (user_id);
        CREATE INDEX IF NOT EXISTS idx_improvement_goals_user_id ON improvement_goals (user_id);
        CREATE INDEX IF NOT EXISTS idx_memory_history_user_id ON memory_update_history (user_id);
        """

        with self.transaction() as conn:
            conn.executescript(schema_sql)
        logger.info("SQLite 資料庫 Schema 初始化完成 (路徑: %s)", self.db_path)
