"""
LoL AI Analyst - 長期記憶資料存取層 (Memory Repository)

實作玩家長期記憶、統計特徵、改善目標與更新歷史之 SQLite 持久化操作。
嚴格遵守 Phase 5 相同之多用戶隔離原則：
- 所有查詢、寫入、更新與刪除皆強制要求並驗證 user_id
- 跨使用者存取立即拋出 UnauthorizedAccessError
- 刪除記憶時僅刪除該使用者的記憶資料表，絕不影響其對戰紀錄或 AI 分析歷史
"""

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from database.connection import DatabaseManager
from database.exceptions import UnauthorizedAccessError
from utils.logger import get_logger
from memory.exceptions import (
    GoalNotFoundError,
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

logger = get_logger(__name__)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _require_valid_user_id(user_id: Optional[str]) -> str:
    if not user_id or not isinstance(user_id, str) or not user_id.strip():
        raise UnauthorizedAccessError("未授權的操作：缺少有效的應用程式使用者識別碼 (user_id)。")
    return user_id.strip()


class MemoryRepository:
    """玩家長期記憶隔離存取器"""

    def __init__(self, db: DatabaseManager):
        self.db = db

    def get_memory_bundle_optional(
        self,
        user_id: str,
        account_id: Optional[str] = None,
    ) -> Optional[PlayerMemoryBundle]:
        """讀取使用者的長期記憶包（若尚未建立則回傳 None）"""
        uid = _require_valid_user_id(user_id)
        account_key = account_id.strip() if account_id else "ALL"

        with self.db.transaction() as conn:
            profile_row = conn.execute(
                """
                SELECT memory_id, user_id, account_id, confidence_level, profile_summary,
                       primary_positions, frequently_played_champions, strengths, weaknesses,
                       processed_match_ids, updated_at
                FROM player_memory_profiles
                WHERE user_id = ? AND account_key = ?
                """,
                (uid, account_key),
            ).fetchone()

            if not profile_row:
                return None

            memory_id = profile_row["memory_id"]
            profile = PlayerMemoryProfile(
                memory_id=memory_id,
                user_id=profile_row["user_id"],
                account_id=profile_row["account_id"],
                confidence_level=profile_row["confidence_level"],
                profile_summary=profile_row["profile_summary"],
                primary_positions=json.loads(profile_row["primary_positions"]),
                frequently_played_champions=json.loads(profile_row["frequently_played_champions"]),
                strengths=json.loads(profile_row["strengths"]),
                weaknesses=json.loads(profile_row["weaknesses"]),
                processed_match_ids=json.loads(profile_row["processed_match_ids"]),
                updated_at=profile_row["updated_at"],
            )

            perf_row = conn.execute(
                """
                SELECT perf_id, memory_id, user_id, total_matches, win_rate, overall_kda,
                       match_average_kda, average_cs_per_min, average_damage_per_min,
                       average_vision_score, champion_statistics, position_statistics,
                       valid_sample_counts, observation_period, updated_at
                FROM performance_memories
                WHERE memory_id = ? AND user_id = ?
                """,
                (memory_id, uid),
            ).fetchone()

            performance: Optional[PerformanceMemory] = None
            if perf_row:
                performance = PerformanceMemory(
                    perf_id=perf_row["perf_id"],
                    memory_id=perf_row["memory_id"],
                    user_id=perf_row["user_id"],
                    total_matches=perf_row["total_matches"],
                    win_rate=perf_row["win_rate"],
                    overall_kda=perf_row["overall_kda"],
                    match_average_kda=perf_row["match_average_kda"],
                    average_cs_per_min=perf_row["average_cs_per_min"],
                    average_damage_per_min=perf_row["average_damage_per_min"],
                    average_vision_score=perf_row["average_vision_score"],
                    champion_statistics=json.loads(perf_row["champion_statistics"]),
                    position_statistics=json.loads(perf_row["position_statistics"]),
                    valid_sample_counts=json.loads(perf_row["valid_sample_counts"]),
                    observation_period=perf_row["observation_period"],
                    updated_at=perf_row["updated_at"],
                )

            history_rows = conn.execute(
                """
                SELECT history_id, memory_id, user_id, update_reason, used_match_ids,
                       previous_summary, new_summary, model_name, created_at
                FROM memory_update_history
                WHERE memory_id = ? AND user_id = ?
                ORDER BY created_at DESC
                LIMIT 20
                """,
                (memory_id, uid),
            ).fetchall()

            history = [
                MemoryUpdateHistory(
                    history_id=h["history_id"],
                    memory_id=h["memory_id"],
                    user_id=h["user_id"],
                    update_reason=h["update_reason"],
                    used_match_ids=json.loads(h["used_match_ids"]),
                    previous_summary=h["previous_summary"],
                    new_summary=h["new_summary"],
                    model_name=h["model_name"],
                    created_at=h["created_at"],
                )
                for h in history_rows
            ]

        goals = self.list_goals(uid, account_id=account_id)
        return PlayerMemoryBundle(
            profile=profile,
            performance=performance,
            goals=goals,
            history=history,
        )

    def get_memory_bundle(
        self,
        user_id: str,
        account_id: Optional[str] = None,
    ) -> PlayerMemoryBundle:
        """讀取使用者的長期記憶包（若不存在則拋出 MemoryNotFoundError）"""
        bundle = self.get_memory_bundle_optional(user_id=user_id, account_id=account_id)
        if bundle is None:
            raise MemoryNotFoundError(f"找不到使用者 '{user_id}' 的長期 AI 記憶資料。")
        return bundle

    def get_memory_by_id(self, memory_id: str, user_id: str) -> PlayerMemoryProfile:
        """依 memory_id 讀取記憶主檔（嚴格檢查擁有權）"""
        uid = _require_valid_user_id(user_id)
        with self.db.transaction() as conn:
            row = conn.execute(
                """
                SELECT memory_id, user_id, account_id, confidence_level, profile_summary,
                       primary_positions, frequently_played_champions, strengths, weaknesses,
                       processed_match_ids, updated_at
                FROM player_memory_profiles
                WHERE memory_id = ?
                """,
                (memory_id,),
            ).fetchone()

        if not row:
            raise MemoryNotFoundError(f"找不到記憶主檔: '{memory_id}'")

        if row["user_id"] != uid:
            logger.warning("跨使用者記憶存取阻擋: user=%s 嘗試讀取屬於 %s 的記憶 %s", uid, row["user_id"], memory_id)
            raise UnauthorizedAccessError("無權存取其他使用者的長期記憶。")

        return PlayerMemoryProfile(
            memory_id=row["memory_id"],
            user_id=row["user_id"],
            account_id=row["account_id"],
            confidence_level=row["confidence_level"],
            profile_summary=row["profile_summary"],
            primary_positions=json.loads(row["primary_positions"]),
            frequently_played_champions=json.loads(row["frequently_played_champions"]),
            strengths=json.loads(row["strengths"]),
            weaknesses=json.loads(row["weaknesses"]),
            processed_match_ids=json.loads(row["processed_match_ids"]),
            updated_at=row["updated_at"],
        )

    def save_memory_state(
        self,
        user_id: str,
        profile: PlayerMemoryProfile,
        performance: PerformanceMemory,
        update_reason: str,
        used_match_ids: List[str],
        previous_summary: Optional[str],
        model_name: Optional[str] = None,
    ) -> PlayerMemoryBundle:
        """
        於單一交易中原子性保存或更新玩家長期記憶主檔、統計特徵與更新歷史。
        嚴格鎖定寫入屬於該 user_id。
        """
        uid = _require_valid_user_id(user_id)
        if profile.user_id != uid or performance.user_id != uid:
            raise UnauthorizedAccessError("記憶寫入之 user_id 與當前授權使用者不一致。")

        if profile.confidence_level not in VALID_CONFIDENCE_LEVELS:
            raise MemoryValidationError(f"無效的記憶可信度狀態: '{profile.confidence_level}'")

        account_key = profile.account_id.strip() if profile.account_id else "ALL"
        now = _utc_now_iso()
        profile.updated_at = now
        performance.updated_at = now

        with self.db.transaction() as conn:
            # 檢查該使用者與 account_key 是否已有記憶紀錄
            existing = conn.execute(
                "SELECT memory_id FROM player_memory_profiles WHERE user_id = ? AND account_key = ?",
                (uid, account_key),
            ).fetchone()

            if existing:
                memory_id = existing["memory_id"]
                profile.memory_id = memory_id
                performance.memory_id = memory_id
                conn.execute(
                    """
                    UPDATE player_memory_profiles
                    SET confidence_level = ?, profile_summary = ?, primary_positions = ?,
                        frequently_played_champions = ?, strengths = ?, weaknesses = ?,
                        processed_match_ids = ?, updated_at = ?
                    WHERE memory_id = ? AND user_id = ?
                    """,
                    (
                        profile.confidence_level,
                        profile.profile_summary,
                        json.dumps(profile.primary_positions, ensure_ascii=False),
                        json.dumps(profile.frequently_played_champions, ensure_ascii=False),
                        json.dumps(profile.strengths, ensure_ascii=False),
                        json.dumps(profile.weaknesses, ensure_ascii=False),
                        json.dumps(profile.processed_match_ids, ensure_ascii=False),
                        now,
                        memory_id,
                        uid,
                    ),
                )
            else:
                memory_id = profile.memory_id or f"mem_{uuid.uuid4().hex[:12]}"
                profile.memory_id = memory_id
                performance.memory_id = memory_id
                conn.execute(
                    """
                    INSERT INTO player_memory_profiles (
                        memory_id, user_id, account_id, account_key, confidence_level,
                        profile_summary, primary_positions, frequently_played_champions,
                        strengths, weaknesses, processed_match_ids, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        memory_id,
                        uid,
                        profile.account_id,
                        account_key,
                        profile.confidence_level,
                        profile.profile_summary,
                        json.dumps(profile.primary_positions, ensure_ascii=False),
                        json.dumps(profile.frequently_played_champions, ensure_ascii=False),
                        json.dumps(profile.strengths, ensure_ascii=False),
                        json.dumps(profile.weaknesses, ensure_ascii=False),
                        json.dumps(profile.processed_match_ids, ensure_ascii=False),
                        now,
                    ),
                )

            # 更新或建立 performance_memories (None 嚴格存為 SQL NULL)
            existing_perf = conn.execute(
                "SELECT perf_id FROM performance_memories WHERE memory_id = ? AND user_id = ?",
                (memory_id, uid),
            ).fetchone()

            if existing_perf:
                performance.perf_id = existing_perf["perf_id"]
                conn.execute(
                    """
                    UPDATE performance_memories
                    SET total_matches = ?, win_rate = ?, overall_kda = ?, match_average_kda = ?,
                        average_cs_per_min = ?, average_damage_per_min = ?, average_vision_score = ?,
                        champion_statistics = ?, position_statistics = ?, valid_sample_counts = ?,
                        observation_period = ?, updated_at = ?
                    WHERE perf_id = ? AND user_id = ?
                    """,
                    (
                        performance.total_matches,
                        performance.win_rate,
                        performance.overall_kda,
                        performance.match_average_kda,
                        performance.average_cs_per_min,
                        performance.average_damage_per_min,
                        performance.average_vision_score,
                        json.dumps(performance.champion_statistics, ensure_ascii=False),
                        json.dumps(performance.position_statistics, ensure_ascii=False),
                        json.dumps(performance.valid_sample_counts, ensure_ascii=False),
                        performance.observation_period,
                        now,
                        performance.perf_id,
                        uid,
                    ),
                )
            else:
                performance.perf_id = performance.perf_id or f"prf_{uuid.uuid4().hex[:12]}"
                conn.execute(
                    """
                    INSERT INTO performance_memories (
                        perf_id, memory_id, user_id, total_matches, win_rate, overall_kda,
                        match_average_kda, average_cs_per_min, average_damage_per_min,
                        average_vision_score, champion_statistics, position_statistics,
                        valid_sample_counts, observation_period, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        performance.perf_id,
                        memory_id,
                        uid,
                        performance.total_matches,
                        performance.win_rate,
                        performance.overall_kda,
                        performance.match_average_kda,
                        performance.average_cs_per_min,
                        performance.average_damage_per_min,
                        performance.average_vision_score,
                        json.dumps(performance.champion_statistics, ensure_ascii=False),
                        json.dumps(performance.position_statistics, ensure_ascii=False),
                        json.dumps(performance.valid_sample_counts, ensure_ascii=False),
                        performance.observation_period,
                        now,
                    ),
                )

            # 寫入稽核紀錄 memory_update_history
            history_id = f"his_{uuid.uuid4().hex[:12]}"
            conn.execute(
                """
                INSERT INTO memory_update_history (
                    history_id, memory_id, user_id, update_reason, used_match_ids,
                    previous_summary, new_summary, model_name, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    history_id,
                    memory_id,
                    uid,
                    update_reason,
                    json.dumps(used_match_ids, ensure_ascii=False),
                    previous_summary,
                    profile.profile_summary,
                    model_name,
                    now,
                ),
            )

        logger.info("已保存長期記憶: user_id=%s, memory_id=%s, matches=%d", uid, memory_id, performance.total_matches)
        return self.get_memory_bundle(user_id=uid, account_id=profile.account_id)

    def delete_user_memory(
        self,
        user_id: str,
        account_id: Optional[str] = None,
        acting_user_id: Optional[str] = None,
    ) -> int:
        """
        刪除指定使用者的長期記憶（包含 Profile、Performance、Goals 與 History）。
        嚴格確保：
        1. 絕不跨使用者刪除
        2. 絕不誤刪使用者的 user_match_records、matches 或 ai_analyses！
        """
        uid = _require_valid_user_id(user_id)
        if acting_user_id is not None and _require_valid_user_id(acting_user_id) != uid:
            raise UnauthorizedAccessError("無權刪除其他使用者的 AI 長期記憶。")

        with self.db.transaction() as conn:
            if account_id:
                account_key = account_id.strip()
                cursor = conn.execute(
                    "DELETE FROM player_memory_profiles WHERE user_id = ? AND account_key = ?",
                    (uid, account_key),
                )
                conn.execute(
                    "DELETE FROM improvement_goals WHERE user_id = ? AND account_id = ?",
                    (uid, account_key),
                )
            else:
                cursor = conn.execute(
                    "DELETE FROM player_memory_profiles WHERE user_id = ?",
                    (uid,),
                )
                conn.execute(
                    "DELETE FROM improvement_goals WHERE user_id = ?",
                    (uid,),
                )

            deleted_count = cursor.rowcount

        logger.info("使用者 %s 已刪除自己的長期記憶 (受影響主檔數: %d)", uid, deleted_count)
        return deleted_count

    # ==================== Improvement Goals 管理 ====================

    def create_goal(
        self,
        user_id: str,
        goal_description: str,
        related_metric: str = "",
        account_id: Optional[str] = None,
        source_analysis_id: Optional[str] = None,
        evidence_match_count: int = 0,
    ) -> ImprovementGoal:
        """建立玩家的改善目標"""
        uid = _require_valid_user_id(user_id)
        desc = (goal_description or "").strip()
        if not desc:
            raise MemoryValidationError("改善目標描述不可為空。")

        goal_id = f"gol_{uuid.uuid4().hex[:12]}"
        now = _utc_now_iso()

        with self.db.transaction() as conn:
            # 確保 source_analysis_id 若有傳入，必須屬於該 user_id
            valid_source_id = source_analysis_id
            if valid_source_id:
                row = conn.execute(
                    "SELECT user_id FROM ai_analyses WHERE analysis_id = ?",
                    (valid_source_id,),
                ).fetchone()
                if not row or row["user_id"] != uid:
                    valid_source_id = None

            conn.execute(
                """
                INSERT INTO improvement_goals (
                    goal_id, user_id, account_id, goal_description, related_metric,
                    source_analysis_id, status, evidence_match_count, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'active', ?, ?, ?)
                """,
                (goal_id, uid, account_id, desc, related_metric.strip(), valid_source_id, evidence_match_count, now, now),
            )

        return ImprovementGoal(
            goal_id=goal_id,
            user_id=uid,
            account_id=account_id,
            goal_description=desc,
            related_metric=related_metric.strip(),
            source_analysis_id=valid_source_id,
            status="active",
            evidence_match_count=evidence_match_count,
            created_at=now,
            updated_at=now,
        )

    def get_goal(self, goal_id: str, user_id: str) -> ImprovementGoal:
        """讀取單一改善目標（嚴格檢查擁有權）"""
        uid = _require_valid_user_id(user_id)
        with self.db.transaction() as conn:
            row = conn.execute(
                """
                SELECT goal_id, user_id, account_id, goal_description, related_metric,
                       source_analysis_id, status, evidence_match_count, created_at, updated_at
                FROM improvement_goals
                WHERE goal_id = ?
                """,
                (goal_id,),
            ).fetchone()

        if not row:
            raise GoalNotFoundError(f"找不到改善目標: '{goal_id}'")

        if row["user_id"] != uid:
            logger.warning("跨使用者目標存取阻擋: user=%s 嘗試讀取屬於 %s 的目標 %s", uid, row["user_id"], goal_id)
            raise UnauthorizedAccessError("無權存取其他使用者的改善目標。")

        return ImprovementGoal(
            goal_id=row["goal_id"],
            user_id=row["user_id"],
            account_id=row["account_id"],
            goal_description=row["goal_description"],
            related_metric=row["related_metric"],
            source_analysis_id=row["source_analysis_id"],
            status=row["status"],
            evidence_match_count=row["evidence_match_count"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def list_goals(
        self,
        user_id: str,
        account_id: Optional[str] = None,
        status: Optional[str] = None,
    ) -> List[ImprovementGoal]:
        """查詢使用者的改善目標清單（強制隔離 user_id）"""
        uid = _require_valid_user_id(user_id)
        query = """
            SELECT goal_id, user_id, account_id, goal_description, related_metric,
                   source_analysis_id, status, evidence_match_count, created_at, updated_at
            FROM improvement_goals
            WHERE user_id = ?
        """
        params: List[Any] = [uid]

        if account_id:
            query += " AND (account_id = ? OR account_id IS NULL)"
            params.append(account_id)
        if status:
            query += " AND status = ?"
            params.append(status)

        query += " ORDER BY created_at DESC"

        with self.db.transaction() as conn:
            rows = conn.execute(query, params).fetchall()

        return [
            ImprovementGoal(
                goal_id=r["goal_id"],
                user_id=r["user_id"],
                account_id=r["account_id"],
                goal_description=r["goal_description"],
                related_metric=r["related_metric"],
                source_analysis_id=r["source_analysis_id"],
                status=r["status"],
                evidence_match_count=r["evidence_match_count"],
                created_at=r["created_at"],
                updated_at=r["updated_at"],
            )
            for r in rows
        ]

    def update_goal_status(
        self,
        goal_id: str,
        user_id: str,
        new_status: str,
        evidence_match_count: Optional[int] = None,
        user_manual_override: bool = False,
    ) -> ImprovementGoal:
        """
        更新改善目標狀態。
        防呆保護：若非使用者手動覆寫，AI 不得單憑少於 3 場比賽就將目標標記為 achieved！
        """
        uid = _require_valid_user_id(user_id)
        if new_status not in VALID_GOAL_STATUSES:
            raise MemoryValidationError(f"無效的目標狀態: '{new_status}'")

        goal = self.get_goal(goal_id=goal_id, user_id=uid)
        effective_evidence = evidence_match_count if evidence_match_count is not None else goal.evidence_match_count

        if new_status == "achieved" and not user_manual_override and effective_evidence < 3:
            raise MemoryUpdateError(
                f"證據不足 (僅 {effective_evidence} 場)：不可單憑一次或過少場次就由系統自動將目標標記為 achieved。"
            )

        now = _utc_now_iso()
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE improvement_goals
                SET status = ?, evidence_match_count = ?, updated_at = ?
                WHERE goal_id = ? AND user_id = ?
                """,
                (new_status, effective_evidence, now, goal_id, uid),
            )

        return self.get_goal(goal_id=goal_id, user_id=uid)
