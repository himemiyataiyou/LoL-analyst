"""
Phase 5 SQLite 資料庫與使用者隔離單元測試套件

使用暫存 SQLite 檔案進行測試（不污染正式開發資料庫，不消耗真實 API 額度）。
驗證項目：
1. 資料庫初始化與資料表建立
2. User 建立、讀取與更新
3. Riot Account 建立與查詢
4. Riot Account 與 User 的關聯
5. Match 建立、查詢與唯一性約束
6. Match 與 Riot Account 的關聯及 Phase 3 NormalizedMatch 還原
7. AI Analysis 建立、查詢與 Phase 4 Schema 還原
8. 同一場 Match 被多位使用者查詢時，不會重複建立整份 Match
9. 使用者只能查詢自己的資料
10. 使用者 A 不得讀取、修改或刪除使用者 B 的資料 (UnauthorizedAccessError)
11. 不存在的 user_id、account_id、match_id 錯誤處理 (RecordNotFoundError)
12. 外鍵約束 (PRAGMA foreign_keys = ON) 與交易回滾 (Rollback) 正常運作
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path

# 將專案根目錄加入 sys.path
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from analysis.normalizer import MatchNormalizer
from llm.schemas import MultiMatchAnalysis, SingleMatchAnalysis
from database import (
    AnalysisRepository,
    DatabaseIntegrityError,
    DatabaseManager,
    DuplicateRecordError,
    LocalUserSessionManager,
    MatchRepository,
    RecordNotFoundError,
    RiotAccountRepository,
    UnauthorizedAccessError,
    UserRepository,
)


def create_mock_raw_match(match_id: str = "TW2_555666", puuid_a: str = "PUUID_A", puuid_b: str = "PUUID_B") -> dict:
    """建立含兩名玩家（使用者 A 與 B 之帳號）的 Mock Match-V5 資料"""
    return {
        "metadata": {
            "matchId": match_id,
            "participants": [puuid_a, puuid_b],
        },
        "info": {
            "gameCreation": 1700000000000,
            "gameDuration": 1800,
            "queueId": 420,
            "gameMode": "CLASSIC",
            "gameType": "MATCHED_GAME",
            "gameVersion": "14.22.1",
            "participants": [
                {
                    "puuid": puuid_a,
                    "riotIdGameName": "PlayerA",
                    "riotIdTagline": "TW2",
                    "championId": 103,
                    "championName": "Ahri",
                    "teamId": 100,
                    "teamPosition": "MIDDLE",
                    "win": True,
                    "kills": 8,
                    "deaths": 2,
                    "assists": 10,
                    "totalDamageDealtToChampions": 25000,
                    "goldEarned": 13500,
                    "totalMinionsKilled": 180,
                    "neutralMinionsKilled": 20,
                    "visionScore": 35,
                },
                {
                    "puuid": puuid_b,
                    "riotIdGameName": "PlayerB",
                    "riotIdTagline": "TW2",
                    "championId": 222,
                    "championName": "Jinx",
                    "teamId": 200,
                    "teamPosition": "BOTTOM",
                    "win": False,
                    "kills": 4,
                    "deaths": 5,
                    "assists": 3,
                    "totalDamageDealtToChampions": 18000,
                    "goldEarned": 11000,
                    "totalMinionsKilled": 170,
                    "neutralMinionsKilled": 5,
                    "visionScore": 20,
                },
            ],
        },
    }


class TestPhase5DatabaseAndIsolation(unittest.TestCase):
    """資料庫與多用戶隔離完整測試"""

    def setUp(self):
        # 每次測試建立獨立暫存 SQLite 檔案，避免污染正式資料庫
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_lol_analyst.db")
        self.db = DatabaseManager(db_path=self.db_path)
        self.db.initialize_schema()

        self.user_repo = UserRepository(self.db)
        self.account_repo = RiotAccountRepository(self.db)
        self.match_repo = MatchRepository(self.db)
        self.analysis_repo = AnalysisRepository(self.db)

    def tearDown(self):
        self.db.close()
        self.temp_dir.cleanup()

    def test_01_schema_initialization(self):
        """1. 測試資料庫初始化與 5 張必要資料表建立"""
        expected_tables = {"users", "riot_accounts", "matches", "user_match_records", "ai_analyses"}
        with self.db.transaction() as conn:
            rows = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
            actual_tables = {r["name"] for r in rows}

        self.assertTrue(expected_tables.issubset(actual_tables))

    def test_02_user_crud(self):
        """2. 測試 User 建立、讀取、更新與刪除"""
        user = self.user_repo.create_user(display_name="召喚師甲")
        self.assertTrue(user.user_id.startswith("usr_"))
        self.assertEqual(user.display_name, "召喚師甲")

        fetched = self.user_repo.get_user(user.user_id)
        self.assertEqual(fetched.display_name, "召喚師甲")

        updated = self.user_repo.update_display_name(user.user_id, "召喚師甲改名")
        self.assertEqual(updated.display_name, "召喚師甲改名")

        # 測試重複建立相同 user_id
        with self.assertRaises(DuplicateRecordError):
            self.user_repo.create_user(display_name="重複", user_id=user.user_id)

    def test_03_and_04_riot_account_binding_and_user_relation(self):
        """3 & 4. 測試 Riot Account 建立、查詢與 User 關聯（Riot ID != 應用程式使用者身分）"""
        user_a = self.user_repo.create_user("UserA")
        acc = self.account_repo.bind_account(
            user_id=user_a.user_id,
            game_name="Faker",
            tag_line="#KR1",
            puuid="PUUID_FAKER",
            region="kr",
        )
        self.assertEqual(acc.user_id, user_a.user_id)
        self.assertEqual(acc.tag_line, "KR1")

        accounts = self.account_repo.list_user_accounts(user_a.user_id)
        self.assertEqual(len(accounts), 1)
        self.assertEqual(accounts[0].puuid, "PUUID_FAKER")

        # 同一使用者不可重複綁定相同 PUUID
        with self.assertRaises(DuplicateRecordError):
            self.account_repo.bind_account(user_a.user_id, "Faker", "KR1", "PUUID_FAKER", "kr")

    def test_05_06_and_08_match_deduplication_and_normalized_roundtrip(self):
        """5, 6 & 8. 測試共用 Match 不重複儲存、帳號關聯及 Phase 3 NormalizedMatch 保存與還原"""
        user_a = self.user_repo.create_user("UserA")
        user_b = self.user_repo.create_user("UserB")
        acc_a = self.account_repo.bind_account(user_a.user_id, "PlayerA", "TW2", "PUUID_A", "tw2")
        acc_b = self.account_repo.bind_account(user_b.user_id, "PlayerB", "TW2", "PUUID_B", "tw2")

        raw_match = create_mock_raw_match("TW2_SHARED_001", "PUUID_A", "PUUID_B")

        # 使用者 A 與 B 各自寫入同一場 raw_match
        self.match_repo.save_raw_match(raw_match)
        self.match_repo.save_raw_match(raw_match)

        # 驗證 matches 資料表中只有 1 筆，不會重複建立整份 Match
        with self.db.transaction() as conn:
            count = conn.execute("SELECT COUNT(*) AS cnt FROM matches WHERE match_id = 'TW2_SHARED_001'").fetchone()["cnt"]
        self.assertEqual(count, 1)

        # 各自保存個人視角之 NormalizedMatch
        norm_a = MatchNormalizer.normalize_match(raw_match, "PUUID_A")
        norm_b = MatchNormalizer.normalize_match(raw_match, "PUUID_B")

        self.match_repo.save_user_match(user_a.user_id, acc_a.account_id, norm_a)
        self.match_repo.save_user_match(user_b.user_id, acc_b.account_id, norm_b)

        # 各自查詢只能看到自己的資料與視角
        matches_a = self.match_repo.list_user_matches(user_a.user_id)
        matches_b = self.match_repo.list_user_matches(user_b.user_id)
        self.assertEqual(len(matches_a), 1)
        self.assertEqual(len(matches_b), 1)
        self.assertEqual(matches_a[0].champion_name, "Ahri")
        self.assertEqual(matches_b[0].champion_name, "Jinx")

        # 驗證 Phase 3 NormalizedMatch 可完整還原
        restored_a = self.match_repo.to_normalized_match(matches_a[0])
        self.assertEqual(restored_a.match_id, "TW2_SHARED_001")
        self.assertEqual(restored_a.player.kills, 8)
        self.assertEqual(restored_a.player.cs, 200)

    def test_07_ai_analysis_save_and_restore(self):
        """7. 測試 Phase 4 SingleMatchAnalysis 與 MultiMatchAnalysis 保存與讀取"""
        user = self.user_repo.create_user("UserA")
        acc = self.account_repo.bind_account(user.user_id, "PlayerA", "TW2", "PUUID_A", "tw2")
        raw_match = create_mock_raw_match("TW2_999", "PUUID_A", "PUUID_B")
        self.match_repo.save_raw_match(raw_match)

        single_analysis = SingleMatchAnalysis(
            match_id="TW2_999",
            champion_name="Ahri",
            position="MIDDLE",
            win=True,
            summary="表現優異",
            strengths=["高傷害佔比"],
            weaknesses=["視野可加強"],
            key_observations=["KDA 9.0"],
            recommendations=["多買控制守衛"],
            data_limitations=[],
            conclusion="穩定發揮",
        )
        saved_single = self.analysis_repo.save_analysis(
            user_id=user.user_id,
            analysis=single_analysis,
            model_name="openai/gpt-oss-120b",
            account_id=acc.account_id,
            match_id="TW2_999",
        )
        self.assertEqual(saved_single.analysis_type, "single_match")
        self.assertEqual(saved_single.match_id, "TW2_999")

        multi_analysis = MultiMatchAnalysis(
            total_matches=1,
            win_rate=100.0,
            overall_kda=9.0,
            match_average_kda=9.0,
            summary="近期勝率 100%",
            strengths=["穩定輸出"],
            weaknesses=["樣本偏少"],
            key_observations=["僅 1 場"],
            champion_insights=["Ahri 表現佳"],
            position_insights=["中路穩健"],
            recommendations=["累積更多場次"],
            data_limitations=["樣本不足 5 場"],
            conclusion="持續加油",
        )
        saved_multi = self.analysis_repo.save_analysis(
            user_id=user.user_id,
            analysis=multi_analysis,
            model_name="openai/gpt-oss-120b",
            match_ids=["TW2_999"],
        )
        self.assertEqual(saved_multi.analysis_type, "multi_match")

        # 讀取與模型還原
        list_res = self.analysis_repo.list_user_analyses(user.user_id)
        self.assertEqual(len(list_res), 2)
        restored_single = self.analysis_repo.to_analysis_model(saved_single)
        self.assertIsInstance(restored_single, SingleMatchAnalysis)
        self.assertEqual(restored_single.summary, "表現優異")

    def test_09_and_10_strict_cross_user_isolation(self):
        """9 & 10. 測試嚴格的多使用者資料隔離：使用者 A 不得讀取、修改或刪除使用者 B 的資料"""
        user_a = self.user_repo.create_user("UserA")
        user_b = self.user_repo.create_user("UserB")

        acc_b = self.account_repo.bind_account(user_b.user_id, "SecretB", "TW2", "PUUID_SECRET_B", "tw2")
        raw_match = create_mock_raw_match("TW2_B_ONLY", "PUUID_A", "PUUID_SECRET_B")
        norm_b = MatchNormalizer.normalize_match(raw_match, "PUUID_SECRET_B")
        self.match_repo.save_user_match(user_b.user_id, acc_b.account_id, norm_b)

        analysis_b = SingleMatchAnalysis(
            match_id="TW2_B_ONLY",
            champion_name="Jinx",
            position="BOTTOM",
            win=False,
            summary="B 的私人分析",
            strengths=["吃兵穩定"],
            weaknesses=["死亡偏多"],
            key_observations=["KDA 1.4"],
            recommendations=["注意走位"],
            data_limitations=[],
            conclusion="再接再厲",
        )
        saved_ana_b = self.analysis_repo.save_analysis(user_b.user_id, analysis_b, "openai/gpt-oss-120b", acc_b.account_id)

        # 1. 使用者 A 查詢自己的清單應皆為空
        self.assertEqual(len(self.account_repo.list_user_accounts(user_a.user_id)), 0)
        self.assertEqual(len(self.match_repo.list_user_matches(user_a.user_id)), 0)
        self.assertEqual(len(self.analysis_repo.list_user_analyses(user_a.user_id)), 0)

        # 2. 使用者 A 嘗試讀取或刪除使用者 B 的 Riot 帳號 -> 必須拋出 UnauthorizedAccessError
        with self.assertRaises(UnauthorizedAccessError):
            self.account_repo.get_account(acc_b.account_id, user_a.user_id)
        with self.assertRaises(UnauthorizedAccessError):
            self.account_repo.unbind_account(acc_b.account_id, user_a.user_id)

        # 3. 使用者 A 嘗試以使用者 B 的 account_id 保存比賽 -> 必須拋出 UnauthorizedAccessError
        with self.assertRaises(UnauthorizedAccessError):
            self.match_repo.save_user_match(user_a.user_id, acc_b.account_id, norm_b)

        # 4. 使用者 A 嘗試讀取或刪除使用者 B 的 AI 分析 -> 必須拋出 UnauthorizedAccessError
        with self.assertRaises(UnauthorizedAccessError):
            self.analysis_repo.get_analysis(saved_ana_b.analysis_id, user_a.user_id)
        with self.assertRaises(UnauthorizedAccessError):
            self.analysis_repo.delete_analysis(saved_ana_b.analysis_id, user_a.user_id)

        # 5. 使用者 A 嘗試直接查詢使用者 B 的比賽紀錄 -> 必須拋出 RecordNotFoundError
        with self.assertRaises(RecordNotFoundError):
            self.match_repo.get_user_match(user_a.user_id, "TW2_B_ONLY")

    def test_11_not_found_error_handling(self):
        """11. 測試不存在的 user_id、account_id、match_id 之錯誤處理"""
        user = self.user_repo.create_user("UserA")

        with self.assertRaises(RecordNotFoundError):
            self.user_repo.get_user("usr_nonexistent")
        with self.assertRaises(RecordNotFoundError):
            self.user_repo.update_display_name("usr_nonexistent", "NewName")
        with self.assertRaises(RecordNotFoundError):
            self.account_repo.get_account("acc_nonexistent", user.user_id)
        with self.assertRaises(RecordNotFoundError):
            self.match_repo.get_raw_match("TW2_NONEXISTENT")
        with self.assertRaises(RecordNotFoundError):
            self.analysis_repo.get_analysis("ana_nonexistent", user.user_id)

    def test_12_foreign_key_constraints_and_transaction_rollback(self):
        """12. 測試外鍵約束生效與交易失敗時自動 Rollback"""
        # 1. 對不存在的 user_id 綁定帳號應觸發外鍵約束例外 DatabaseIntegrityError
        with self.assertRaises(DatabaseIntegrityError):
            self.account_repo.bind_account("usr_does_not_exist", "Ghost", "TW2", "PUUID_GHOST", "tw2")

        # 2. 測試交易中途拋出例外時，先前寫入的操作必須完整 Rollback
        user = self.user_repo.create_user("RollbackTestUser")
        try:
            with self.db.transaction() as conn:
                conn.execute(
                    "UPDATE users SET display_name = ? WHERE user_id = ?",
                    ("ShouldBeRolledBack", user.user_id),
                )
                raise RuntimeError("模擬中途失敗觸發 Rollback")
        except RuntimeError:
            pass

        # 驗證名稱仍維持原狀，未被提交
        after_rollback = self.user_repo.get_user(user.user_id)
        self.assertEqual(after_rollback.display_name, "RollbackTestUser")

    def test_13_user_identity_persistence_across_reloads(self):
        """13. 測試開發階段 user_id 產生、唯一性及重新載入/重啟應用程式後之持續性"""
        session_mgr = LocalUserSessionManager(self.user_repo)

        # 首次進入無 persisted_user_id -> 核發全新 128-bit UUIDv4 user_id
        user1 = session_mgr.resolve_or_create_user(persisted_user_id=None, default_display_name="玩家一")
        user2 = session_mgr.resolve_or_create_user(persisted_user_id=None, default_display_name="玩家二")
        self.assertNotEqual(user1.user_id, user2.user_id)
        self.assertEqual(len(user1.user_id), 36)  # 'usr_' + 32 hex chars

        # 模擬重新整理頁面或重新啟動應用程式 (建立全新 DatabaseManager 指向同一個 DB 檔)
        restarted_db = DatabaseManager(db_path=self.db_path)
        restarted_mgr = LocalUserSessionManager(UserRepository(restarted_db))
        restored_user1 = restarted_mgr.resolve_or_create_user(persisted_user_id=user1.user_id)
        self.assertEqual(restored_user1.user_id, user1.user_id)
        self.assertEqual(restored_user1.display_name, "玩家一")

        # 驗證本機暫存檔保存與讀取 user_id
        from database.session import load_local_user_id, save_local_user_id
        state_file = Path(self.temp_dir.name) / "local_session.json"
        save_local_user_id(user1.user_id, state_file)
        self.assertEqual(load_local_user_id(state_file), user1.user_id)
        restarted_db.close()

    def test_14_comprehensive_security_and_unauthorized_user_id_guards(self):
        """14. 全面安全性檢查：空/無效 user_id 阻擋、跨用戶讀取/修改/刪除阻擋"""
        user_a = self.user_repo.create_user("UserA")
        user_b = self.user_repo.create_user("UserB")
        acc_b = self.account_repo.bind_account(user_b.user_id, "SecretB", "TW2", "PUUID_B_SEC", "tw2")
        raw_match = create_mock_raw_match("TW2_SEC_MATCH", "PUUID_A_SEC", "PUUID_B_SEC")
        norm_b = MatchNormalizer.normalize_match(raw_match, "PUUID_B_SEC")
        self.match_repo.save_user_match(user_b.user_id, acc_b.account_id, norm_b)

        ana_b = self.analysis_repo.save_analysis(
            user_b.user_id,
            SingleMatchAnalysis(
                match_id="TW2_SEC_MATCH",
                champion_name="Jinx",
                position="BOTTOM",
                win=False,
                summary="B 的分析",
                strengths=["s"],
                weaknesses=["w"],
                key_observations=["o"],
                recommendations=["r"],
                data_limitations=[],
                conclusion="c",
            ),
            "openai/gpt-oss-120b",
            acc_b.account_id,
        )

        # 1. 空字串或 None user_id 不得存取任何 Repository
        for bad_uid in ("", "   ", None):
            with self.assertRaises(UnauthorizedAccessError):
                self.account_repo.list_user_accounts(bad_uid)  # type: ignore
            with self.assertRaises(UnauthorizedAccessError):
                self.match_repo.list_user_matches(bad_uid)  # type: ignore
            with self.assertRaises(UnauthorizedAccessError):
                self.analysis_repo.list_user_analyses(bad_uid)  # type: ignore

        # 2. 使用者 A 不能修改或刪除使用者 B 的 UserRecord (透過 acting_user_id)
        with self.assertRaises(UnauthorizedAccessError):
            self.user_repo.update_display_name(user_b.user_id, "Hacked", acting_user_id=user_a.user_id)
        with self.assertRaises(UnauthorizedAccessError):
            self.user_repo.delete_user(user_b.user_id, acting_user_id=user_a.user_id)

        # 3. 使用者 A 不能透過 account_id / match_id / analysis_id 讀取或刪除 B 的資料
        with self.assertRaises(UnauthorizedAccessError):
            self.account_repo.get_account(acc_b.account_id, user_a.user_id)
        with self.assertRaises(RecordNotFoundError):
            # matches 表雖共用原始資料，但 user_match_records 嚴格隔離
            self.match_repo.get_user_match(user_a.user_id, "TW2_SEC_MATCH")
        with self.assertRaises(UnauthorizedAccessError):
            self.analysis_repo.get_analysis(ana_b.analysis_id, user_a.user_id)
        with self.assertRaises(UnauthorizedAccessError):
            self.analysis_repo.delete_analysis(ana_b.analysis_id, user_a.user_id)


if __name__ == "__main__":
    unittest.main()
