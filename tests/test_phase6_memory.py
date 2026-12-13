"""
Phase 6 持久化 AI 長期記憶單元測試套件

使用暫存 SQLite 資料庫與 Mock GroqClient 進行測試（不消耗真實 Riot/Groq API 額度）。
涵蓋全部 15 項驗收需求：
1. 新使用者建立初始記憶
2. 歷史比賽資料能正確產生長期統計
3. 新增比賽後能更新記憶
4. 重複執行更新不會重複計算同一場比賽
5. None 與 0 能正確區分
6. 樣本不足時標記 insufficient_data 或 tentative
7. LLM 不得修改 Python 計算出的統計數字
8. LLM 產生不合法格式時有合理錯誤處理
9. 新記憶能正確比較舊記憶
10. 改善目標建立、更新及查詢 (含 <3 場不可自動標記 achieved 防呆)
11. 使用者能查看自己的記憶
12. 使用者不能讀取其他人的記憶
13. 使用者不能修改或刪除其他人的記憶
14. 刪除記憶不會誤刪除使用者的比賽資料與分析紀錄
15. 沒有任何記憶時，Phase 4 原本的分析仍能正常執行
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from analysis.normalizer import MatchNormalizer
from database import (
    DatabaseManager,
    MatchRepository,
    RiotAccountRepository,
    UnauthorizedAccessError,
    UserRepository,
)
from llm.analyzer import LoLMatchAnalyzer
from llm.exceptions import LLMOutputValidationError
from llm.groq_client import GroqClient
from llm.schemas import SingleMatchAnalysis
from memory import (
    MemoryNotFoundError,
    MemoryRepository,
    MemoryUpdateError,
    PlayerMemoryService,
    determine_confidence_level,
)


def create_mock_raw_match(
    match_id: str,
    puuid: str,
    win: bool = True,
    kills: int = 8,
    deaths: int = 2,
    assists: int = 10,
    champ: str = "Ahri",
    pos: str = "MIDDLE",
    vision: int = 30,
    damage: int = 24000,
) -> dict:
    return {
        "metadata": {"matchId": match_id, "participants": [puuid]},
        "info": {
            "gameCreation": 1700000000000,
            "gameDuration": 1800,
            "queueId": 420,
            "gameMode": "CLASSIC",
            "gameType": "MATCHED_GAME",
            "gameVersion": "14.22.1",
            "participants": [
                {
                    "puuid": puuid,
                    "riotIdGameName": "TestPlayer",
                    "riotIdTagline": "TW2",
                    "championId": 103,
                    "championName": champ,
                    "teamId": 100,
                    "teamPosition": pos,
                    "win": win,
                    "kills": kills,
                    "deaths": deaths,
                    "assists": assists,
                    "totalDamageDealtToChampions": damage,
                    "goldEarned": 13500,
                    "totalMinionsKilled": 180,
                    "neutralMinionsKilled": 20,
                    "visionScore": vision,
                }
            ],
        },
    }


class TestPhase6LongTermMemory(unittest.TestCase):
    """Phase 6 AI 長期記憶系統完整測試"""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_phase6_memory.db")
        self.db = DatabaseManager(db_path=self.db_path)
        self.db.initialize_schema()

        self.user_repo = UserRepository(self.db)
        self.account_repo = RiotAccountRepository(self.db)
        self.match_repo = MatchRepository(self.db)
        self.memory_repo = MemoryRepository(self.db)

        self.mock_llm = MagicMock(spec=GroqClient)
        self.mock_llm.model = "openai/gpt-oss-120b"
        self.service = PlayerMemoryService(db=self.db, llm_client=self.mock_llm)

        # 建立測試使用者 A 與 B
        self.user_a = self.user_repo.create_user("PlayerA")
        self.user_b = self.user_repo.create_user("PlayerB")
        self.acc_a = self.account_repo.bind_account(self.user_a.user_id, "Alpha", "TW2", "PUUID_A", "tw2")
        self.acc_b = self.account_repo.bind_account(self.user_b.user_id, "Beta", "TW2", "PUUID_B", "tw2")

    def tearDown(self):
        self.db.close()
        self.temp_dir.cleanup()

    def _mock_llm_response(self, summary: str = "近期表現穩定", goals=None):
        payload = {
            "profile_summary": summary,
            "strengths": ["輸出穩定"],
            "weaknesses": ["視野需加強"],
            "suggested_goals": goals or [{"goal_description": "提升視野分數", "related_metric": "vision_score"}],
        }
        self.mock_llm.chat_completion.return_value = json.dumps(payload, ensure_ascii=False)

    def test_01_and_06_new_user_initial_memory_and_confidence_levels(self):
        """1 & 6. 測試新使用者無比賽時建立 insufficient_data 初始記憶，且 Python 嚴格控制可信度分級"""
        self.assertEqual(determine_confidence_level(0), "insufficient_data")
        self.assertEqual(determine_confidence_level(2), "insufficient_data")
        self.assertEqual(determine_confidence_level(3), "tentative")
        self.assertEqual(determine_confidence_level(7), "tentative")
        self.assertEqual(determine_confidence_level(8), "confirmed")

        # 0 場比賽不應呼叫 LLM，直接建立 insufficient_data 記憶
        bundle = self.service.build_or_update_memory(self.user_a.user_id)
        self.assertEqual(bundle.profile.confidence_level, "insufficient_data")
        self.assertEqual(bundle.performance.total_matches, 0)
        self.mock_llm.chat_completion.assert_not_called()

    def test_02_03_04_and_09_build_update_dedup_and_compare_old_memory(self):
        """2, 3, 4 & 9. 測試歷史比賽產生統計、新增比賽更新記憶、去重不重複計算、新舊記憶比較"""
        # 寫入 3 場比賽 (應為 tentative)
        for i in range(1, 4):
            raw = create_mock_raw_match(f"TW2_M{i}", "PUUID_A", win=(i <= 2))
            norm = MatchNormalizer.normalize_match(raw, "PUUID_A")
            self.match_repo.save_user_match(self.user_a.user_id, self.acc_a.account_id, norm)

        self._mock_llm_response(summary="前 3 場初步表現良好，勝率 66.7%。")
        bundle_1 = self.service.build_or_update_memory(self.user_a.user_id, update_reason="初次建立")

        self.assertEqual(bundle_1.profile.confidence_level, "tentative")
        self.assertEqual(bundle_1.performance.total_matches, 3)
        self.assertEqual(bundle_1.performance.win_rate, 66.7)
        self.assertEqual(self.mock_llm.chat_completion.call_count, 1)

        # 4. 重複執行更新（無新比賽且未 force_refresh）-> 不重複計算、不重呼 LLM
        bundle_repeat = self.service.build_or_update_memory(self.user_a.user_id)
        self.assertEqual(bundle_repeat.performance.total_matches, 3)
        self.assertEqual(self.mock_llm.chat_completion.call_count, 1)

        # 3 & 9. 新增第 4~8 場比賽 (達到 confirmed >= 8)，檢查舊記憶摘要有傳入 LLM 且寫入 history
        for i in range(4, 9):
            raw = create_mock_raw_match(f"TW2_M{i}", "PUUID_A", win=True)
            norm = MatchNormalizer.normalize_match(raw, "PUUID_A")
            self.match_repo.save_user_match(self.user_a.user_id, self.acc_a.account_id, norm)

        self._mock_llm_response(summary="累積 8 場後趨勢確認，勝率提升至 87.5%。")
        bundle_2 = self.service.build_or_update_memory(self.user_a.user_id, update_reason="新增第4-8場")

        self.assertEqual(bundle_2.profile.confidence_level, "confirmed")
        self.assertEqual(bundle_2.performance.total_matches, 8)
        self.assertEqual(bundle_2.performance.win_rate, 87.5)
        self.assertEqual(len(bundle_2.history), 2)
        self.assertEqual(bundle_2.history[0].previous_summary, "前 3 場初步表現良好，勝率 66.7%。")
        self.assertEqual(bundle_2.history[0].new_summary, "累積 8 場後趨勢確認，勝率提升至 87.5%。")

        # 驗證傳給 LLM 的 user prompt 包含先前的記憶摘要
        last_call_messages = self.mock_llm.chat_completion.call_args[1]["messages"]
        self.assertIn("前 3 場初步表現良好，勝率 66.7%。", last_call_messages[1]["content"])

    def test_05_none_and_zero_distinction_preserved_in_memory(self):
        """5. 測試 None 與真實 0 在 PerformanceMemory 中正確區分與保存"""
        # M1: 真實死亡 0 次, 但 visionScore 缺失 (None)
        raw1 = create_mock_raw_match("TW2_ZERO", "PUUID_A", kills=5, deaths=0, assists=5, vision=None)
        norm1 = MatchNormalizer.normalize_match(raw1, "PUUID_A")
        self.match_repo.save_user_match(self.user_a.user_id, self.acc_a.account_id, norm1)

        self._mock_llm_response(summary="1 場樣本資料不足。")
        bundle = self.service.build_or_update_memory(self.user_a.user_id)

        # 0 死亡讓 KDA 正常算成 10.0；visionScore 缺失讓 average_vision_score 保留為 None，不可補 0！
        self.assertEqual(bundle.performance.overall_kda, 10.0)
        self.assertIsNone(bundle.performance.average_vision_score)

    def test_07_and_08_llm_cannot_alter_python_stats_and_invalid_output_handling(self):
        """7 & 8. 測試 LLM 無法竄改 Python 計算數字，且不合法 LLM 輸出會拋出錯誤而不毀損 DB"""
        raw = create_mock_raw_match("TW2_M1", "PUUID_A", win=True)
        norm = MatchNormalizer.normalize_match(raw, "PUUID_A")
        self.match_repo.save_user_match(self.user_a.user_id, self.acc_a.account_id, norm)

        # 即使 LLM 嘗試在 JSON 中回傳假造數值欄位或空摘要
        self.mock_llm.chat_completion.return_value = "這不是合法 JSON"
        with self.assertRaises(LLMOutputValidationError):
            self.service.build_or_update_memory(self.user_a.user_id)

        # 驗證 DB 尚未被寫入毀損記憶
        self.assertIsNone(self.service.get_memory(self.user_a.user_id))

        # LLM 回傳空 profile_summary
        self.mock_llm.chat_completion.return_value = json.dumps({"profile_summary": "", "strengths": [], "weaknesses": []})
        with self.assertRaises(MemoryUpdateError):
            self.service.build_or_update_memory(self.user_a.user_id)

        # 正常 LLM 回傳但企圖夾帶錯誤英雄/統計 -> Python 鎖定實際統計與實際英雄
        self.mock_llm.chat_completion.return_value = json.dumps({
            "profile_summary": "正常摘要",
            "strengths": ["不錯"],
            "weaknesses": ["無"],
            "total_matches": 999,
            "win_rate": 0.0,
        })
        bundle = self.service.build_or_update_memory(self.user_a.user_id)
        self.assertEqual(bundle.performance.total_matches, 1)
        self.assertEqual(bundle.performance.win_rate, 100.0)
        self.assertEqual(bundle.profile.frequently_played_champions, ["Ahri"])

    def test_10_improvement_goals_lifecycle_and_evidence_guard(self):
        """10. 測試改善目標建立、查詢與更新（不可單憑 <3 場自動標記 achieved）"""
        goal = self.memory_repo.create_goal(
            user_id=self.user_a.user_id,
            goal_description="每分鐘補刀提升至 7.5",
            related_metric="cs_per_minute",
            evidence_match_count=1,
        )
        self.assertEqual(goal.status, "active")

        # 僅 1 場證據不可自動標記 achieved
        with self.assertRaises(MemoryUpdateError):
            self.memory_repo.update_goal_status(goal.goal_id, self.user_a.user_id, "achieved", evidence_match_count=1)

        # 可標記為 improving
        improving = self.memory_repo.update_goal_status(goal.goal_id, self.user_a.user_id, "improving", evidence_match_count=2)
        self.assertEqual(improving.status, "improving")

        # 累積 >= 3 場證據後可標記為 achieved
        achieved = self.memory_repo.update_goal_status(goal.goal_id, self.user_a.user_id, "achieved", evidence_match_count=3)
        self.assertEqual(achieved.status, "achieved")

    def test_11_12_13_and_14_isolation_and_safe_deletion(self):
        """11, 12, 13 & 14. 測試查看記憶、嚴格跨用戶隔離及刪除記憶不誤刪比賽資料"""
        raw_a = create_mock_raw_match("TW2_A1", "PUUID_A")
        norm_a = MatchNormalizer.normalize_match(raw_a, "PUUID_A")
        self.match_repo.save_user_match(self.user_a.user_id, self.acc_a.account_id, norm_a)

        self._mock_llm_response("A 的專屬記憶")
        bundle_a = self.service.build_or_update_memory(self.user_a.user_id)
        goal_a = bundle_a.goals[0]

        # 11. 使用者 A 能查看自己的記憶
        fetched_a = self.service.get_memory(self.user_a.user_id)
        self.assertIsNotNone(fetched_a)
        self.assertEqual(fetched_a.profile.profile_summary, "A 的專屬記憶")

        # 12 & 13. 使用者 B 無法讀取、更新或刪除使用者 A 的記憶與目標
        self.assertIsNone(self.service.get_memory(self.user_b.user_id))
        with self.assertRaises(UnauthorizedAccessError):
            self.memory_repo.get_memory_by_id(bundle_a.profile.memory_id, self.user_b.user_id)
        with self.assertRaises(UnauthorizedAccessError):
            self.memory_repo.get_goal(goal_a.goal_id, self.user_b.user_id)
        with self.assertRaises(UnauthorizedAccessError):
            self.memory_repo.update_goal_status(goal_a.goal_id, self.user_b.user_id, "dismissed")
        with self.assertRaises(UnauthorizedAccessError):
            self.service.delete_memory(self.user_a.user_id, acting_user_id=self.user_b.user_id)

        # 14. 使用者 A 刪除自己的記憶後，記憶消失，但比賽紀錄 (user_match_records) 必須完整保留！
        deleted = self.service.delete_memory(self.user_a.user_id, acting_user_id=self.user_a.user_id)
        self.assertEqual(deleted, 1)
        self.assertIsNone(self.service.get_memory(self.user_a.user_id))
        self.assertEqual(len(self.memory_repo.list_goals(self.user_a.user_id)), 0)
        # 比賽資料依然安全存在
        remaining_matches = self.match_repo.list_user_matches(self.user_a.user_id)
        self.assertEqual(len(remaining_matches), 1)
        self.assertEqual(remaining_matches[0].match_id, "TW2_A1")

    def test_15_phase4_analyzer_works_with_and_without_memory(self):
        """15. 測試無記憶時 Phase 4 分析正常執行；有記憶時正確帶入歷史對照上下文"""
        raw = create_mock_raw_match("TW2_ANA_1", "PUUID_A")
        norm = MatchNormalizer.normalize_match(raw, "PUUID_A")

        mock_analyzer_client = MagicMock(spec=GroqClient)
        mock_analyzer_client.chat_completion.return_value = json.dumps({
            "summary": "單場覆盤完成",
            "strengths": ["輸出佳"],
            "weaknesses": ["插眼少"],
            "key_observations": ["KDA 9.0"],
            "recommendations": ["多買真眼"],
            "data_limitations": [],
            "conclusion": "繼續保持",
        }, ensure_ascii=False)
        analyzer = LoLMatchAnalyzer(client=mock_analyzer_client)

        # 無記憶時正常執行
        res_no_mem = analyzer.analyze_single_match(norm, memory_context=None)
        self.assertIsInstance(res_no_mem, SingleMatchAnalysis)
        prompt_no_mem = mock_analyzer_client.chat_completion.call_args[1]["messages"][1]["content"]
        self.assertNotIn("玩家歷史長期記憶", prompt_no_mem)

        # 有記憶時正確注入上下文
        self.match_repo.save_user_match(self.user_a.user_id, self.acc_a.account_id, norm)
        self._mock_llm_response("長期輸出穩定但視野分數偏低")
        bundle = self.service.build_or_update_memory(self.user_a.user_id)

        res_with_mem = analyzer.analyze_single_match(norm, memory_context=bundle)
        self.assertIsInstance(res_with_mem, SingleMatchAnalysis)
        prompt_with_mem = mock_analyzer_client.chat_completion.call_args[1]["messages"][1]["content"]
        self.assertIn("玩家歷史長期記憶", prompt_with_mem)
        self.assertIn("長期輸出穩定但視野分數偏低", prompt_with_mem)


if __name__ == "__main__":
    unittest.main()
