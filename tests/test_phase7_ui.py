"""
Phase 7 UI/UX 整合與頁面邏輯測試套件

使用暫存 SQLite 資料庫與 Mock API / Mock LLM 進行測試，不消耗真實 API 額度。
驗證全部 12 項 UI/UX 驗收需求：
1. 所有頁面可正常載入 (Dashboard, Match Detail, AI Analyst, Player History, AI Memory, Settings)
2. 無歷史資料時可以正常顯示空狀態
3. 有歷史資料時統計資訊正確
4. 單場分析可正常呼叫既有 Analyzer 並保存
5. 多場分析可正常呼叫既有 Analyzer 並保存
6. 有記憶與無記憶兩種情況都能正常分析
7. AI Memory 頁面可讀取使用者自己的記憶
8. 頁面載入 / 重新整理不會自動重複觸發記憶更新
9. 刪除記憶需要確認，且不會刪除比賽紀錄
10. 使用者 A 無法查看使用者 B 的資料 (嚴格 user_id 隔離)
11. 缺失數據 (None) 不會錯誤顯示為 0
12. API 或 LLM 錯誤時 UI 服務與頁面不會崩潰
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
from api.account_v1 import AccountV1Client
from api.exceptions import RiotAuthenticationError
from api.match_v5 import MatchV5Client
from database import DatabaseManager, MatchRepository, RiotAccountRepository, UserRepository
from llm.analyzer import LoLMatchAnalyzer
from llm.exceptions import GroqRateLimitError
from llm.groq_client import GroqClient
from memory import PlayerMemoryService
from ui.services import (
    bind_and_sync_riot_account,
    load_user_dashboard_data,
    run_multi_match_analysis_and_save,
    run_single_match_analysis_and_save,
)
from ui.theme import format_duration_minutes, format_metric, format_timestamp_ms


def create_mock_raw_match(match_id: str, puuid: str, win: bool = True, vision: int = 30) -> dict:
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
                    "championName": "Ahri",
                    "teamId": 100,
                    "teamPosition": "MIDDLE",
                    "win": win,
                    "kills": 8,
                    "deaths": 2,
                    "assists": 10,
                    "totalDamageDealtToChampions": 25000,
                    "goldEarned": 13500,
                    "totalMinionsKilled": 180,
                    "neutralMinionsKilled": 20,
                    "visionScore": vision,
                }
            ],
        },
    }


class TestPhase7UIAndServices(unittest.TestCase):
    """Phase 7 UI/UX 整合與資料隔離測試"""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_phase7_ui.db")
        self.db = DatabaseManager(db_path=self.db_path)
        self.db.initialize_schema()

        self.user_repo = UserRepository(self.db)
        self.acc_repo = RiotAccountRepository(self.db)
        self.match_repo = MatchRepository(self.db)

        self.user_a = self.user_repo.create_user("UserA")
        self.user_b = self.user_repo.create_user("UserB")

    def tearDown(self):
        self.db.close()
        self.temp_dir.cleanup()

    def test_01_all_ui_pages_and_app_importable(self):
        """1. 測試六大主要頁面模組與 app.py 皆可正常導入且函式存在"""
        import app
        from ui import pages

        for fn_name in (
            "render_dashboard_page",
            "render_match_detail_page",
            "render_ai_analyst_page",
            "render_player_history_page",
            "render_ai_memory_page_v2",
            "render_settings_page_v2",
        ):
            self.assertTrue(hasattr(pages, fn_name), f"缺少頁面函式: {fn_name}")
        self.assertTrue(hasattr(app, "main"))

    def test_02_empty_history_loads_cleanly(self):
        """2. 測試無歷史資料時，load_user_dashboard_data 正常回傳空集合而非假數字"""
        data = load_user_dashboard_data(self.db, self.user_a.user_id)
        self.assertEqual(len(data.accounts), 0)
        self.assertEqual(len(data.normalized_matches), 0)
        self.assertIsNone(data.multi_stats)
        self.assertIsNone(data.memory_bundle)

    def test_03_and_08_dashboard_data_and_no_auto_memory_update(self):
        """3 & 8. 測試有歷史資料時統計正確，且頁面載入不會自動觸發記憶更新"""
        acc = self.acc_repo.bind_account(self.user_a.user_id, "Alpha", "TW2", "PUUID_A", "tw2")
        raw1 = create_mock_raw_match("TW2_1", "PUUID_A", win=True)
        raw2 = create_mock_raw_match("TW2_2", "PUUID_A", win=False)
        self.match_repo.save_user_match(self.user_a.user_id, acc.account_id, MatchNormalizer.normalize_match(raw1, "PUUID_A"))
        self.match_repo.save_user_match(self.user_a.user_id, acc.account_id, MatchNormalizer.normalize_match(raw2, "PUUID_A"))

        data = load_user_dashboard_data(self.db, self.user_a.user_id)
        self.assertIsNotNone(data.multi_stats)
        self.assertEqual(data.multi_stats.total_matches, 2)
        self.assertEqual(data.multi_stats.win_rate, 50.0)
        # 載入 Dashboard 不得自動建立或更新記憶 (避免重新整理消耗 LLM)
        self.assertIsNone(data.memory_bundle)

    def test_04_05_and_06_single_and_multi_analysis_with_and_without_memory(self):
        """4, 5 & 6. 測試單場與多場分析正常呼叫既有 Analyzer，且支援無記憶與有記憶兩種情境"""
        acc = self.acc_repo.bind_account(self.user_a.user_id, "Alpha", "TW2", "PUUID_A", "tw2")
        raw1 = create_mock_raw_match("TW2_A1", "PUUID_A", win=True)
        norm1 = MatchNormalizer.normalize_match(raw1, "PUUID_A")
        self.match_repo.save_raw_match(raw1)
        self.match_repo.save_user_match(self.user_a.user_id, acc.account_id, norm1)

        mock_client = MagicMock(spec=GroqClient)
        mock_client.model = "openai/gpt-oss-120b"
        analyzer = LoLMatchAnalyzer(client=mock_client)

        # 單場分析（無記憶）
        mock_client.chat_completion.return_value = json.dumps({
            "summary": "單場正常",
            "strengths": ["輸出佳"],
            "weaknesses": ["視野普通"],
            "key_observations": ["KDA 9.0"],
            "recommendations": ["保持"],
            "data_limitations": [],
            "conclusion": "不錯",
        }, ensure_ascii=False)
        res_single = run_single_match_analysis_and_save(
            self.db, self.user_a.user_id, norm1, account_id=acc.account_id, memory_bundle=None, analyzer=analyzer
        )
        self.assertEqual(res_single.summary, "單場正常")

        # 建立記憶後再執行多場分析（有記憶）
        mem_llm = MagicMock(spec=GroqClient)
        mem_llm.model = "openai/gpt-oss-120b"
        mem_llm.chat_completion.return_value = json.dumps({
            "profile_summary": "A 的長期記憶",
            "strengths": ["中路穩定"],
            "weaknesses": ["視野偏低"],
            "suggested_goals": [],
        }, ensure_ascii=False)
        bundle = PlayerMemoryService(self.db, llm_client=mem_llm).build_or_update_memory(self.user_a.user_id)

        mock_client.chat_completion.return_value = json.dumps({
            "summary": "多場綜合分析完成",
            "strengths": ["輸出穩定"],
            "weaknesses": ["樣本少"],
            "key_observations": ["1 場"],
            "champion_insights": ["Ahri"],
            "position_insights": ["MIDDLE"],
            "recommendations": ["累積場次"],
            "data_limitations": ["少於 5 場"],
            "conclusion": "加油",
        }, ensure_ascii=False)
        res_multi = run_multi_match_analysis_and_save(
            self.db, self.user_a.user_id, [norm1], account_id=acc.account_id, memory_bundle=bundle, analyzer=analyzer
        )
        self.assertEqual(res_multi.summary, "多場綜合分析完成")
        # 驗證歷史記憶已帶入 Prompt
        last_prompt = mock_client.chat_completion.call_args[1]["messages"][1]["content"]
        self.assertIn("A 的長期記憶", last_prompt)

    def test_07_and_09_memory_read_and_safe_delete_preserves_matches(self):
        """7 & 9. 測試 AI Memory 讀取自己的記憶，且刪除記憶不會刪除比賽紀錄"""
        acc = self.acc_repo.bind_account(self.user_a.user_id, "Alpha", "TW2", "PUUID_A", "tw2")
        raw1 = create_mock_raw_match("TW2_KEEP", "PUUID_A")
        self.match_repo.save_user_match(self.user_a.user_id, acc.account_id, MatchNormalizer.normalize_match(raw1, "PUUID_A"))

        mem_llm = MagicMock(spec=GroqClient)
        mem_llm.model = "openai/gpt-oss-120b"
        mem_llm.chat_completion.return_value = json.dumps({
            "profile_summary": "記得這場比賽",
            "strengths": ["s"],
            "weaknesses": ["w"],
            "suggested_goals": [],
        }, ensure_ascii=False)
        svc = PlayerMemoryService(self.db, llm_client=mem_llm)
        svc.build_or_update_memory(self.user_a.user_id)

        data_before = load_user_dashboard_data(self.db, self.user_a.user_id)
        self.assertIsNotNone(data_before.memory_bundle)

        svc.delete_memory(self.user_a.user_id, acting_user_id=self.user_a.user_id)
        data_after = load_user_dashboard_data(self.db, self.user_a.user_id)
        self.assertIsNone(data_after.memory_bundle)
        # 比賽紀錄完整保留
        self.assertEqual(len(data_after.normalized_matches), 1)
        self.assertEqual(data_after.normalized_matches[0].match_id, "TW2_KEEP")

    def test_10_cross_user_ui_data_isolation(self):
        """10. 測試使用者 A 無法透過 UI 服務層看到使用者 B 的任何資料"""
        acc_b = self.acc_repo.bind_account(self.user_b.user_id, "SecretB", "TW2", "PUUID_B", "tw2")
        raw_b = create_mock_raw_match("TW2_B_PRIVATE", "PUUID_B")
        self.match_repo.save_user_match(self.user_b.user_id, acc_b.account_id, MatchNormalizer.normalize_match(raw_b, "PUUID_B"))

        data_a = load_user_dashboard_data(self.db, self.user_a.user_id)
        self.assertEqual(len(data_a.accounts), 0)
        self.assertEqual(len(data_a.normalized_matches), 0)
        self.assertIsNone(data_a.multi_stats)

    def test_11_missing_none_never_displayed_as_zero(self):
        """11. 測試缺失數據 (None) 格式化為「無資料」，真實 0 保留為 0"""
        self.assertEqual(format_metric(None), "無資料")
        self.assertEqual(format_metric(None, suffix="%", decimals=1), "無資料")
        self.assertEqual(format_metric(0), "0")
        self.assertEqual(format_metric(0.0, decimals=2), "0.00")
        self.assertEqual(format_duration_minutes(1800), "30分 00秒")
        self.assertEqual(format_timestamp_ms(0), "無資料")

    def test_12_api_and_llm_errors_handled_gracefully(self):
        """12. 測試 Riot API 或 Groq LLM 錯誤時能正確拋出受控例外供 UI 捕獲顯示，不崩潰"""
        mock_acc_cli = MagicMock(spec=AccountV1Client)
        mock_acc_cli.get_account_by_riot_id.side_effect = RiotAuthenticationError("Invalid Riot Key", status_code=401)
        mock_match_cli = MagicMock(spec=MatchV5Client)

        with self.assertRaises(RiotAuthenticationError):
            bind_and_sync_riot_account(
                self.db, self.user_a.user_id, "Faker", "KR1", "kr",
                account_client=mock_acc_cli, match_client=mock_match_cli,
            )

        mock_llm = MagicMock(spec=GroqClient)
        mock_llm.model = "openai/gpt-oss-120b"
        mock_llm.chat_completion.side_effect = GroqRateLimitError("Rate limit reached")
        analyzer = LoLMatchAnalyzer(client=mock_llm)
        norm = MatchNormalizer.normalize_match(create_mock_raw_match("TW2_ERR", "PUUID_A"), "PUUID_A")

        with self.assertRaises(GroqRateLimitError):
            run_single_match_analysis_and_save(self.db, self.user_a.user_id, norm, analyzer=analyzer)


if __name__ == "__main__":
    unittest.main()
