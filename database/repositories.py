"""
LoL AI Analyst - 資料存取層 (Repositories)

實作多使用者資料隔離與資料庫 CRUD 操作：
- UserRepository: 應用程式使用者管理 (與 Riot ID 分離)
- RiotAccountRepository: 綁定 Riot 帳號管理 (含嚴格 user_id 權限隔離)
- MatchRepository: 共用 Match 原始資料去重保存 + 個人 NormalizedMatch 紀錄管理
- AnalysisRepository: AI 單場與多場分析結果保存與讀取
"""

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Union

from analysis.models import NormalizedMatch, NormalizedParticipant
from llm.schemas import MultiMatchAnalysis, SingleMatchAnalysis
from utils.logger import get_logger
from database.connection import DatabaseManager
from database.exceptions import (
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

logger = get_logger(__name__)


def _utc_now_iso() -> str:
    """取得標準 UTC ISO-8601 時間字串"""
    return datetime.now(timezone.utc).isoformat()


def _require_valid_user_id(user_id: Optional[str]) -> str:
    """強制檢查必須提供非空且有效的 user_id，防止未授權或空字串繞過"""
    if not user_id or not isinstance(user_id, str) or not user_id.strip():
        raise UnauthorizedAccessError("未授權的操作：缺少有效的應用程式使用者識別碼 (user_id)。")
    return user_id.strip()


class UserRepository:
    """應用程式使用者資料存取器"""

    def __init__(self, db: DatabaseManager):
        self.db = db

    def create_user(
        self,
        display_name: str = "Summoner",
        user_id: Optional[str] = None,
    ) -> UserRecord:
        """建立新的應用程式使用者（採用完整 128-bit UUIDv4，避免碰撞）"""
        uid = (user_id or f"usr_{uuid.uuid4().hex}").strip()
        if not uid:
            raise ValueError("user_id 不可為空。")
        name = (display_name or "Summoner").strip()
        now = _utc_now_iso()

        try:
            with self.db.transaction() as conn:
                conn.execute(
                    """
                    INSERT INTO users (user_id, display_name, created_at, updated_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (uid, name, now, now),
                )
        except sqlite3.IntegrityError as e:
            raise DuplicateRecordError(f"使用者 ID '{uid}' 已存在。") from e

        logger.info("建立應用程式使用者: user_id=%s", uid)
        return UserRecord(user_id=uid, display_name=name, created_at=now, updated_at=now)

    def get_user(self, user_id: str) -> UserRecord:
        """依 user_id 讀取使用者資料"""
        uid = _require_valid_user_id(user_id)
        with self.db.transaction() as conn:
            row = conn.execute(
                "SELECT user_id, display_name, created_at, updated_at FROM users WHERE user_id = ?",
                (uid,),
            ).fetchone()

        if not row:
            raise RecordNotFoundError(f"找不到使用者: '{uid}'")

        return UserRecord(
            user_id=row["user_id"],
            display_name=row["display_name"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def update_display_name(
        self,
        user_id: str,
        new_display_name: str,
        acting_user_id: Optional[str] = None,
    ) -> UserRecord:
        """更新使用者顯示名稱（若指定 acting_user_id，嚴禁跨用戶修改）"""
        uid = _require_valid_user_id(user_id)
        if acting_user_id is not None and _require_valid_user_id(acting_user_id) != uid:
            raise UnauthorizedAccessError("無權修改其他使用者的個人資料。")

        now = _utc_now_iso()
        clean_name = (new_display_name or "").strip()
        if not clean_name:
            raise ValueError("顯示名稱不可為空。")

        with self.db.transaction() as conn:
            cursor = conn.execute(
                """
                UPDATE users
                SET display_name = ?, updated_at = ?
                WHERE user_id = ?
                """,
                (clean_name, now, uid),
            )
            if cursor.rowcount == 0:
                raise RecordNotFoundError(f"無法更新：找不到使用者 '{uid}'")

        return self.get_user(uid)

    def delete_user(self, user_id: str, acting_user_id: Optional[str] = None) -> None:
        """刪除使用者（聯級清除所屬帳號、對戰關聯與分析紀錄；嚴禁跨用戶刪除）"""
        uid = _require_valid_user_id(user_id)
        if acting_user_id is not None and _require_valid_user_id(acting_user_id) != uid:
            raise UnauthorizedAccessError("無權刪除其他使用者的帳號與資料。")

        with self.db.transaction() as conn:
            cursor = conn.execute("DELETE FROM users WHERE user_id = ?", (uid,))
            if cursor.rowcount == 0:
                raise RecordNotFoundError(f"無法刪除：找不到使用者 '{uid}'")
        logger.info("已刪除使用者及其關聯資料: user_id=%s", uid)


class RiotAccountRepository:
    """使用者綁定之 Riot 帳號存取器（強制隔離 user_id）"""

    def __init__(self, db: DatabaseManager):
        self.db = db

    def bind_account(
        self,
        user_id: str,
        game_name: str,
        tag_line: str,
        puuid: str,
        region: str,
    ) -> RiotAccountRecord:
        """為指定使用者綁定 Riot Games 帳號"""
        uid = _require_valid_user_id(user_id)
        account_id = f"acc_{uuid.uuid4().hex[:12]}"
        clean_tag = tag_line.strip().lstrip("#")
        now = _utc_now_iso()

        try:
            with self.db.transaction() as conn:
                conn.execute(
                    """
                    INSERT INTO riot_accounts (account_id, user_id, game_name, tag_line, puuid, region, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (account_id, uid, game_name.strip(), clean_tag, puuid.strip(), region.lower().strip(), now),
                )
        except sqlite3.IntegrityError as e:
            err_msg = str(e).lower()
            if "unique" in err_msg:
                raise DuplicateRecordError("此使用者已綁定過相同的 Riot 帳號 (PUUID 重複)。") from e
            raise DatabaseIntegrityError(f"綁定 Riot 帳號失敗（請確認 user_id '{uid}' 是否存在）: {str(e)}") from e

        logger.info("使用者 %s 已綁定 Riot 帳號: %s#%s (account_id=%s)", uid, game_name, clean_tag, account_id)
        return RiotAccountRecord(
            account_id=account_id,
            user_id=uid,
            game_name=game_name.strip(),
            tag_line=clean_tag,
            puuid=puuid.strip(),
            region=region.lower().strip(),
            created_at=now,
        )

    def get_account(self, account_id: str, user_id: str) -> RiotAccountRecord:
        """讀取特定 Riot 帳號（強制檢查擁有權）"""
        uid = _require_valid_user_id(user_id)
        with self.db.transaction() as conn:
            row = conn.execute(
                """
                SELECT account_id, user_id, game_name, tag_line, puuid, region, created_at
                FROM riot_accounts
                WHERE account_id = ?
                """,
                (account_id,),
            ).fetchone()

        if not row:
            raise RecordNotFoundError(f"找不到 Riot 帳號紀錄: '{account_id}'")

        if row["user_id"] != uid:
            logger.warning("跨使用者存取阻擋: user=%s 嘗試讀取屬於 %s 的帳號 %s", uid, row["user_id"], account_id)
            raise UnauthorizedAccessError("無權存取其他使用者的 Riot 帳號資料。")

        return RiotAccountRecord(
            account_id=row["account_id"],
            user_id=row["user_id"],
            game_name=row["game_name"],
            tag_line=row["tag_line"],
            puuid=row["puuid"],
            region=row["region"],
            created_at=row["created_at"],
        )

    def list_user_accounts(self, user_id: str) -> List[RiotAccountRecord]:
        """僅查詢指定使用者名下的所有 Riot 帳號"""
        uid = _require_valid_user_id(user_id)
        with self.db.transaction() as conn:
            rows = conn.execute(
                """
                SELECT account_id, user_id, game_name, tag_line, puuid, region, created_at
                FROM riot_accounts
                WHERE user_id = ?
                ORDER BY created_at DESC
                """,
                (uid,),
            ).fetchall()

        return [
            RiotAccountRecord(
                account_id=r["account_id"],
                user_id=r["user_id"],
                game_name=r["game_name"],
                tag_line=r["tag_line"],
                puuid=r["puuid"],
                region=r["region"],
                created_at=r["created_at"],
            )
            for r in rows
        ]

    def unbind_account(self, account_id: str, user_id: str) -> None:
        """解除綁定 Riot 帳號（強制檢查擁有權）"""
        # 先檢查存在與擁有權
        self.get_account(account_id=account_id, user_id=user_id)

        with self.db.transaction() as conn:
            conn.execute(
                "DELETE FROM riot_accounts WHERE account_id = ? AND user_id = ?",
                (account_id, user_id),
            )
        logger.info("使用者 %s 已解除綁定帳號: account_id=%s", user_id, account_id)


class MatchRepository:
    """對戰資料與個人歷史關聯存取器"""

    def __init__(self, db: DatabaseManager):
        self.db = db

    def save_raw_match(self, raw_match: Dict[str, Any]) -> MatchRecord:
        """
        保存 Match-V5 原始比賽資料。
        同一場 match_id 在資料庫中只會保存一份，不會因多名使用者查詢而重複建立。
        """
        metadata = raw_match.get("metadata") or {}
        info = raw_match.get("info") or {}
        match_id = str(metadata.get("matchId") or info.get("gameId") or "").strip()
        if not match_id:
            raise ValueError("原始比賽資料缺少有效的 matchId。")

        game_creation = int(info.get("gameCreation") or 0)
        raw_duration = float(info.get("gameDuration") or 0.0)
        game_duration = raw_duration / 1000.0 if raw_duration > 10000 else raw_duration
        queue_id = int(info.get("queueId") or 0)
        game_mode = str(info.get("gameMode") or "")
        game_version = str(info.get("gameVersion") or "")
        raw_json = json.dumps(raw_match, ensure_ascii=False)
        now = _utc_now_iso()

        with self.db.transaction() as conn:
            # 使用 INSERT OR IGNORE 確保共用 matches 表不會重複寫入同場比賽
            conn.execute(
                """
                INSERT OR IGNORE INTO matches (
                    match_id, game_creation, game_duration, queue_id,
                    game_mode, game_version, raw_data, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (match_id, game_creation, game_duration, queue_id, game_mode, game_version, raw_json, now),
            )

        return self.get_raw_match(match_id)

    def get_raw_match(self, match_id: str) -> MatchRecord:
        """讀取共用的原始比賽資料"""
        with self.db.transaction() as conn:
            row = conn.execute(
                """
                SELECT match_id, game_creation, game_duration, queue_id,
                       game_mode, game_version, raw_data, created_at
                FROM matches
                WHERE match_id = ?
                """,
                (match_id,),
            ).fetchone()

        if not row:
            raise RecordNotFoundError(f"資料庫中找不到比賽資料: '{match_id}'")

        return MatchRecord(
            match_id=row["match_id"],
            game_creation=row["game_creation"],
            game_duration=row["game_duration"],
            queue_id=row["queue_id"],
            game_mode=row["game_mode"],
            game_version=row["game_version"],
            raw_data=json.loads(row["raw_data"]),
            created_at=row["created_at"],
        )

    def save_user_match(
        self,
        user_id: str,
        account_id: str,
        normalized_match: NormalizedMatch,
    ) -> UserMatchRecord:
        """
        保存使用者視角的正規化對戰紀錄，並建立與使用者及 Riot 帳號的關聯。
        若相同 (user_id, account_id, match_id) 已存在則進行更新，避免重複建立。
        """
        # 1. 強制確認 account_id 確實存在且屬於該 user_id
        account_repo = RiotAccountRepository(self.db)
        account_repo.get_account(account_id=account_id, user_id=user_id)

        p = normalized_match.player
        record_id = f"rec_{uuid.uuid4().hex[:12]}"
        norm_json = json.dumps(normalized_match.to_dict(), ensure_ascii=False)
        now = _utc_now_iso()

        with self.db.transaction() as conn:
            # 確保 matches 表中存在對應主鍵（若尚未寫入原始資料，先建立輕量中繼紀錄）
            conn.execute(
                """
                INSERT OR IGNORE INTO matches (
                    match_id, game_creation, game_duration, queue_id,
                    game_mode, game_version, raw_data, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    normalized_match.match_id,
                    normalized_match.game_creation,
                    normalized_match.game_duration,
                    normalized_match.queue_id,
                    normalized_match.game_mode,
                    normalized_match.game_version,
                    "{}",
                    now,
                ),
            )

            # 檢查是否已有該使用者與帳號的對戰紀錄
            existing = conn.execute(
                """
                SELECT record_id, created_at FROM user_match_records
                WHERE user_id = ? AND account_id = ? AND match_id = ?
                """,
                (user_id, account_id, normalized_match.match_id),
            ).fetchone()

            if existing:
                record_id = existing["record_id"]
                created_at = existing["created_at"]
                conn.execute(
                    """
                    UPDATE user_match_records
                    SET puuid = ?, champion_name = ?, position = ?, win = ?,
                        kills = ?, deaths = ?, assists = ?, normalized_data = ?
                    WHERE record_id = ? AND user_id = ?
                    """,
                    (
                        p.puuid,
                        p.champion_name,
                        p.position,
                        1 if p.win else 0,
                        p.kills,
                        p.deaths,
                        p.assists,
                        norm_json,
                        record_id,
                        user_id,
                    ),
                )
            else:
                created_at = now
                conn.execute(
                    """
                    INSERT INTO user_match_records (
                        record_id, user_id, account_id, match_id, puuid,
                        champion_name, position, win, kills, deaths, assists,
                        normalized_data, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        record_id,
                        user_id,
                        account_id,
                        normalized_match.match_id,
                        p.puuid,
                        p.champion_name,
                        p.position,
                        1 if p.win else 0,
                        p.kills,
                        p.deaths,
                        p.assists,
                        norm_json,
                        created_at,
                    ),
                )

        return UserMatchRecord(
            record_id=record_id,
            user_id=user_id,
            account_id=account_id,
            match_id=normalized_match.match_id,
            puuid=p.puuid,
            champion_name=p.champion_name,
            position=p.position,
            win=p.win,
            kills=p.kills,
            deaths=p.deaths,
            assists=p.assists,
            normalized_data=normalized_match.to_dict(),
            created_at=created_at,
        )

    def get_user_match(
        self,
        user_id: str,
        match_id: str,
        account_id: Optional[str] = None,
    ) -> UserMatchRecord:
        """讀取特定使用者的單場比賽關聯紀錄（強制限定 user_id）"""
        uid = _require_valid_user_id(user_id)
        query = """
            SELECT record_id, user_id, account_id, match_id, puuid,
                   champion_name, position, win, kills, deaths, assists,
                   normalized_data, created_at
            FROM user_match_records
            WHERE user_id = ? AND match_id = ?
        """
        params: List[Any] = [uid, match_id]
        if account_id:
            query += " AND account_id = ?"
            params.append(account_id)

        with self.db.transaction() as conn:
            row = conn.execute(query, params).fetchone()

        if not row:
            raise RecordNotFoundError(f"使用者 '{user_id}' 名下找不到比賽紀錄 '{match_id}'。")

        return self._row_to_user_match_record(row)

    def list_user_matches(
        self,
        user_id: str,
        account_id: Optional[str] = None,
        queue_id: Optional[int] = None,
        limit: int = 20,
    ) -> List[UserMatchRecord]:
        """查詢特定使用者的歷史對戰清單（強制隔離 user_id）"""
        uid = _require_valid_user_id(user_id)
        query = """
            SELECT um.record_id, um.user_id, um.account_id, um.match_id, um.puuid,
                   um.champion_name, um.position, um.win, um.kills, um.deaths, um.assists,
                   um.normalized_data, um.created_at
            FROM user_match_records um
            JOIN matches m ON um.match_id = m.match_id
            WHERE um.user_id = ?
        """
        params: List[Any] = [uid]

        if account_id:
            query += " AND um.account_id = ?"
            params.append(account_id)
        if queue_id is not None:
            query += " AND m.queue_id = ?"
            params.append(queue_id)

        query += " ORDER BY m.game_creation DESC, um.created_at DESC LIMIT ?"
        params.append(limit)

        with self.db.transaction() as conn:
            rows = conn.execute(query, params).fetchall()

        return [self._row_to_user_match_record(r) for r in rows]

    @staticmethod
    def _row_to_user_match_record(row: sqlite3.Row) -> UserMatchRecord:
        return UserMatchRecord(
            record_id=row["record_id"],
            user_id=row["user_id"],
            account_id=row["account_id"],
            match_id=row["match_id"],
            puuid=row["puuid"],
            champion_name=row["champion_name"],
            position=row["position"],
            win=bool(row["win"]),
            kills=row["kills"],
            deaths=row["deaths"],
            assists=row["assists"],
            normalized_data=json.loads(row["normalized_data"]),
            created_at=row["created_at"],
        )

    @staticmethod
    def to_normalized_match(record: UserMatchRecord) -> NormalizedMatch:
        """將資料庫中的 UserMatchRecord 還原為 Phase 3 NormalizedMatch 物件"""
        d = record.normalized_data
        p_dict = d["player"]
        player = NormalizedParticipant(**p_dict)
        return NormalizedMatch(
            match_id=d["match_id"],
            game_mode=d["game_mode"],
            game_type=d["game_type"],
            queue_id=d["queue_id"],
            queue_name=d["queue_name"],
            is_ranked_solo=d["is_ranked_solo"],
            game_duration=d["game_duration"],
            game_version=d["game_version"],
            game_creation=d["game_creation"],
            game_end_timestamp=d.get("game_end_timestamp"),
            is_remake=d["is_remake"],
            player=player,
            team_total_kills=d.get("team_total_kills"),
            team_total_damage_to_champions=d.get("team_total_damage_to_champions"),
            data_quality_issues=d.get("data_quality_issues", []),
        )


class AnalysisRepository:
    """AI 分析報告歷史存取器（強制隔離 user_id）"""

    def __init__(self, db: DatabaseManager):
        self.db = db

    def save_analysis(
        self,
        user_id: str,
        analysis: Union[SingleMatchAnalysis, MultiMatchAnalysis],
        model_name: str,
        account_id: Optional[str] = None,
        match_id: Optional[str] = None,
        match_ids: Optional[List[str]] = None,
    ) -> AIAnalysisRecord:
        """保存單場或多場 AI 分析結果，並關聯至所屬使用者與比賽資料"""
        uid = _require_valid_user_id(user_id)
        # 若指定 account_id，強制確認屬於該 user_id
        if account_id:
            RiotAccountRepository(self.db).get_account(account_id=account_id, user_id=uid)

        if isinstance(analysis, SingleMatchAnalysis):
            analysis_type = "single_match"
            target_match_id = match_id or analysis.match_id
            target_match_ids = match_ids or [target_match_id]
        elif isinstance(analysis, MultiMatchAnalysis):
            analysis_type = "multi_match"
            target_match_id = None
            target_match_ids = match_ids or []
        else:
            raise ValueError("不支援的分析結果型別，預期為 SingleMatchAnalysis 或 MultiMatchAnalysis。")

        analysis_id = f"ana_{uuid.uuid4().hex[:12]}"
        result_json = json.dumps(analysis.to_dict(), ensure_ascii=False)
        match_ids_json = json.dumps(target_match_ids, ensure_ascii=False)
        now = _utc_now_iso()

        try:
            with self.db.transaction() as conn:
                # 若 match_id 尚未存在於 matches 中，設為 None 以免外鍵失敗（或應由呼叫方先存比賽）
                valid_match_id = target_match_id
                if valid_match_id:
                    exists = conn.execute("SELECT 1 FROM matches WHERE match_id = ?", (valid_match_id,)).fetchone()
                    if not exists:
                        valid_match_id = None

                conn.execute(
                    """
                    INSERT INTO ai_analyses (
                        analysis_id, user_id, account_id, match_id, match_ids_json,
                        analysis_type, analysis_result, model_name, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        analysis_id,
                        user_id,
                        account_id,
                        valid_match_id,
                        match_ids_json,
                        analysis_type,
                        result_json,
                        model_name,
                        now,
                    ),
                )
        except sqlite3.IntegrityError as e:
            raise DatabaseIntegrityError(f"保存 AI 分析失敗（請確認使用者是否存在）: {str(e)}") from e

        logger.info("已保存 AI 分析結果: analysis_id=%s, user_id=%s, type=%s", analysis_id, user_id, analysis_type)
        return AIAnalysisRecord(
            analysis_id=analysis_id,
            user_id=user_id,
            account_id=account_id,
            match_id=valid_match_id,
            match_ids=target_match_ids,
            analysis_type=analysis_type,
            analysis_result=analysis.to_dict(),
            model_name=model_name,
            created_at=now,
        )

    def get_analysis(self, analysis_id: str, user_id: str) -> AIAnalysisRecord:
        """讀取單筆 AI 分析結果（強制檢查擁有權）"""
        uid = _require_valid_user_id(user_id)
        with self.db.transaction() as conn:
            row = conn.execute(
                """
                SELECT analysis_id, user_id, account_id, match_id, match_ids_json,
                       analysis_type, analysis_result, model_name, created_at
                FROM ai_analyses
                WHERE analysis_id = ?
                """,
                (analysis_id,),
            ).fetchone()

        if not row:
            raise RecordNotFoundError(f"找不到 AI 分析紀錄: '{analysis_id}'")

        if row["user_id"] != uid:
            logger.warning("跨使用者存取阻擋: user=%s 嘗試讀取屬於 %s 的分析 %s", uid, row["user_id"], analysis_id)
            raise UnauthorizedAccessError("無權存取其他使用者的 AI 分析報告。")

        return self._row_to_analysis_record(row)

    def list_user_analyses(
        self,
        user_id: str,
        analysis_type: Optional[str] = None,
        limit: int = 20,
    ) -> List[AIAnalysisRecord]:
        """查詢特定使用者的 AI 分析歷史清單（強制隔離 user_id）"""
        uid = _require_valid_user_id(user_id)
        query = """
            SELECT analysis_id, user_id, account_id, match_id, match_ids_json,
                   analysis_type, analysis_result, model_name, created_at
            FROM ai_analyses
            WHERE user_id = ?
        """
        params: List[Any] = [uid]
        if analysis_type:
            query += " AND analysis_type = ?"
            params.append(analysis_type)

        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)

        with self.db.transaction() as conn:
            rows = conn.execute(query, params).fetchall()

        return [self._row_to_analysis_record(r) for r in rows]

    def delete_analysis(self, analysis_id: str, user_id: str) -> None:
        """刪除指定的 AI 分析紀錄（強制檢查擁有權）"""
        self.get_analysis(analysis_id=analysis_id, user_id=user_id)
        with self.db.transaction() as conn:
            conn.execute(
                "DELETE FROM ai_analyses WHERE analysis_id = ? AND user_id = ?",
                (analysis_id, user_id),
            )
        logger.info("使用者 %s 已刪除 AI 分析紀錄: analysis_id=%s", user_id, analysis_id)

    @staticmethod
    def _row_to_analysis_record(row: sqlite3.Row) -> AIAnalysisRecord:
        return AIAnalysisRecord(
            analysis_id=row["analysis_id"],
            user_id=row["user_id"],
            account_id=row["account_id"],
            match_id=row["match_id"],
            match_ids=json.loads(row["match_ids_json"]),
            analysis_type=row["analysis_type"],
            analysis_result=json.loads(row["analysis_result"]),
            model_name=row["model_name"],
            created_at=row["created_at"],
        )

    @staticmethod
    def to_analysis_model(record: AIAnalysisRecord) -> Union[SingleMatchAnalysis, MultiMatchAnalysis]:
        """將資料庫中的 AIAnalysisRecord 還原為 Phase 4 Schema 模型"""
        if record.analysis_type == "single_match":
            return SingleMatchAnalysis.from_dict(record.analysis_result)
        return MultiMatchAnalysis.from_dict(record.analysis_result)
