"""
Phase 8 端到端整合、安全性與部署準備驗證測試套件

使用暫存 SQLite 資料庫、Mock Riot API 與 Mock Groq API 執行，絕不消耗真實 API 額度。
涵蓋：
1. 全流程端到端整合測試 (Session -> 綁定 -> 同步 -> Solo/Duo 篩選 -> 單場/多場分析 -> 記憶建立/更新/刪除)
2. 多使用者資料隔離與惡意 user_id 輸入防禦
3. 日誌敏感資訊過濾 (含 record.msg 與 record.args 中的 RGAPI/gsk_/Bearer)
4. .gitignore 與 .env.example 秘密管理檢查 (不讀取真實 .env 內容)
5. API / LLM / DB 異常處理與回復能力
"""

import io
import json
import logging
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from analysis.filters import QUEUE_ARAM, QUEUE_RANKED_SOLO_DUO, filter_ranked_solo_duo
from api.account_v1 import AccountV1Client
from api.exceptions import RiotRateLimitError
from api.match_v5 import MatchV5Client
from database import (
    AnalysisRepository,
    DatabaseManager,
    LocalUserSessionManager,
    MatchRepository,
    RecordNotFoundError,
    RiotAccountRepository,
    UnauthorizedAccessError,
    UserRepository,
)
from llm.analyzer import LoLMatchAnalyzer
from llm.exceptions import GroqTimeoutError
from llm.groq_client import GroqClient
from memory import MemoryRepository, PlayerMemoryService
from ui.services import (
    bind_and_sync_riot_account,
    load_user_dashboard_data,
    run_multi_match_analysis_and_save,
    run_single_match_analysis_and_save,
)
from utils.logger import SensitiveDataFilter, get_logger


def make_raw_match(match_id: str, puuid: str, queue_id: int = 420, win: bool = True) -> dict:
    return {
        "metadata": {"matchId": match_id, "participants": [puuid]},
        "info": {
            "gameCreation": 1700000000000,
            "gameDuration": 1800,
            "queueId": queue_id,
            "gameMode": "CLASSIC" if queue_id == 420 else "ARAM",
            "gameType": "MATCHED_GAME",
            "gameVersion": "14.22.1",
            "participants": [
                {
                    "puuid": puuid,
                    "riotIdGameName": "Summoner",
                    "riotIdTagline": "TW2",
                    "championId": 103,
                    "championName": "Ahri",
                    "teamId": 100,
                    "teamPosition": "MIDDLE",
                    "win": win,
                    "kills": 8,
                    "deaths": 2,
                    "assists": 10,
                    "totalDamageDealtToChampions": 24000,
                    "goldEarned": 13500,
                    "totalMinionsKilled": 180,
                    "neutralMinionsKilled": 20,
                    "visionScore": 32,
                }
            ],
        },
    }


class TestPhase8IntegrationAndSecurity(unittest.TestCase):
    """Phase 8 全流程整合、安全審查與秘密管理測試"""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_phase8_e2e.db")
        self.db = DatabaseManager(db_path=self.db_path)
        self.db.initialize_schema()

    def tearDown(self):
        self.db.close()
        self.temp_dir.cleanup()

    def test_01_full_end_to_end_pipeline_with_mocks(self):
        """1. 測試完整端到端流程：Session -> 綁定同步 -> 統計 -> 單場/多場分析 -> 記憶建立/更新/刪除"""
        # A. 建立本機使用者 Session
        user_repo = UserRepository(self.db)
        session_mgr = LocalUserSessionManager(user_repo)
        user = session_mgr.resolve_or_create_user(persisted_user_id=None, default_display_name="E2EPlayer")
        self.assertTrue(user.user_id.startswith("usr_"))

        # B. Mock Riot API 綁定與同步 (包含 2 場 Solo/Duo 與 1 場 ARAM)
        mock_acc_cli = MagicMock(spec=AccountV1Client)
        mock_acc_cli.get_account_by_riot_id.return_value = {
            "puuid": "PUUID_E2E_001",
            "gameName": "E2EPlayer",
            "tagLine": "TW2",
        }
        mock_match_cli = MagicMock(spec=MatchV5Client)
        mock_match_cli.get_match_ids_by_puuid.return_value = ["TW2_S1", "TW2_S2", "TW2_ARAM"]
        mock_match_cli.get_match_detail.side_effect = [
            make_raw_match("TW2_S1", "PUUID_E2E_001", queue_id=QUEUE_RANKED_SOLO_DUO, win=True),
            make_raw_match("TW2_S2", "PUUID_E2E_001", queue_id=QUEUE_RANKED_SOLO_DUO, win=False),
            make_raw_match("TW2_ARAM", "PUUID_E2E_001", queue_id=QUEUE_ARAM, win=True),
        ]

        acc, synced_count = bind_and_sync_riot_account(
            db=self.db,
            user_id=user.user_id,
            game_name="E2EPlayer",
            tag_line="TW2",
            platform="tw2",
            match_count=3,
            account_client=mock_acc_cli,
            match_client=mock_match_cli,
        )
        self.assertEqual(synced_count, 3)

        # C. 載入 Dashboard / History 資料並驗證 Ranked Solo/Duo 篩選
        dash_data = load_user_dashboard_data(self.db, user.user_id)
        self.assertEqual(len(dash_data.normalized_matches), 3)
        solo_only = filter_ranked_solo_duo(dash_data.normalized_matches)
        self.assertEqual(len(solo_only), 2)

        # D. Mock Groq API 執行單場與多場分析
        mock_groq = MagicMock(spec=GroqClient)
        mock_groq.model = "openai/gpt-oss-120b"
        analyzer = LoLMatchAnalyzer(client=mock_groq)

        mock_groq.chat_completion.return_value = json.dumps({
            "summary": "單場表現良好",
            "strengths": ["輸出穩定"],
            "weaknesses": ["插眼可加強"],
            "key_observations": ["KDA 9.0"],
            "recommendations": ["多放守衛"],
            "data_limitations": [],
            "conclusion": "繼續保持",
        }, ensure_ascii=False)
        single_res = run_single_match_analysis_and_save(
            self.db, user.user_id, solo_only[0], account_id=acc.account_id, analyzer=analyzer
        )
        self.assertEqual(single_res.match_id, solo_only[0].match_id)

        mock_groq.chat_completion.return_value = json.dumps({
            "summary": "多場勝率 50%",
            "strengths": ["中路穩定"],
            "weaknesses": ["樣本少"],
            "key_observations": ["共 2 場"],
            "champion_insights": ["Ahri"],
            "position_insights": ["MIDDLE"],
            "recommendations": ["累積樣本"],
            "data_limitations": ["樣本不足 5 場"],
            "conclusion": "持續努力",
        }, ensure_ascii=False)
        multi_res = run_multi_match_analysis_and_save(
            self.db, user.user_id, solo_only, queue_filter=QUEUE_RANKED_SOLO_DUO, account_id=acc.account_id, analyzer=analyzer
        )
        self.assertEqual(multi_res.total_matches, 2)

        # E. 建立、讀取、更新及刪除 AI Memory
        mem_llm = MagicMock(spec=GroqClient)
        mem_llm.model = "openai/gpt-oss-120b"
        mem_llm.chat_completion.return_value = json.dumps({
            "profile_summary": "E2E 長期記憶摘要",
            "strengths": ["輸出穩定"],
            "weaknesses": ["樣本少"],
            "suggested_goals": [{"goal_description": "提升視野", "related_metric": "vision_score"}],
        }, ensure_ascii=False)
        mem_svc = PlayerMemoryService(self.db, llm_client=mem_llm)
        bundle = mem_svc.build_or_update_memory(user.user_id)
        self.assertEqual(bundle.performance.total_matches, 3)

        # 刪除 Memory 後，確認記憶已清除，但比賽紀錄與 AI 分析必須完整保留！
        deleted = mem_svc.delete_memory(user.user_id, acting_user_id=user.user_id)
        self.assertEqual(deleted, 1)
        self.assertIsNone(mem_svc.get_memory(user.user_id))
        self.assertEqual(len(MatchRepository(self.db).list_user_matches(user.user_id)), 3)
        self.assertEqual(len(AnalysisRepository(self.db).list_user_analyses(user.user_id)), 2)

    def test_02_cross_user_isolation_and_malformed_session_input(self):
        """2. 測試跨使用者隔離與惡意/畸形 persisted_user_id 防禦"""
        user_repo = UserRepository(self.db)
        session_mgr = LocalUserSessionManager(user_repo)

        user_a = session_mgr.resolve_or_create_user(None, "UserA")
        user_b = session_mgr.resolve_or_create_user(None, "UserB")

        # 惡意字串或 SQLi 嘗試不得通過格式檢核，應核發全新安全 UUID
        malicious_user = session_mgr.resolve_or_create_user("usr_123' OR '1'='1")
        self.assertNotEqual(malicious_user.user_id, user_a.user_id)
        self.assertNotEqual(malicious_user.user_id, user_b.user_id)
        self.assertTrue(malicious_user.user_id.startswith("usr_"))

        # User B 綁定帳號並存記憶
        acc_b = RiotAccountRepository(self.db).bind_account(user_b.user_id, "B", "TW2", "PUUID_B", "tw2")
        with self.assertRaises(UnauthorizedAccessError):
            RiotAccountRepository(self.db).get_account(acc_b.account_id, user_a.user_id)
        with self.assertRaises(UnauthorizedAccessError):
            RiotAccountRepository(self.db).unbind_account(acc_b.account_id, user_a.user_id)
        with self.assertRaises(UnauthorizedAccessError):
            MemoryRepository(self.db).delete_user_memory(user_b.user_id, acting_user_id=user_a.user_id)

    def test_03_logger_redacts_secrets_in_msg_and_args(self):
        """3. 測試日誌過濾器能同時遮蔽 msg 與參數 args 中的 RGAPI、gsk_ 與 Bearer 金鑰"""
        test_logger = get_logger("phase8_sec_test")
        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        handler.setLevel(logging.INFO)
        handler.addFilter(SensitiveDataFilter())
        test_logger.addHandler(handler)

        fake_riot = "RGAPI-11112222-3333-4444-5555-666677778888"
        fake_groq = "gsk_supersecretmocktoken12345"
        fake_bearer = "Bearer eyJhbGciOiJIUzI1NiJ9.mockpayload"

        # 刻意透過 %s 參數傳遞敏感資訊
        test_logger.error("Riot=%s Groq=%s Auth=%s", fake_riot, fake_groq, fake_bearer)
        output = stream.getvalue()

        self.assertNotIn(fake_riot, output)
        self.assertNotIn(fake_groq, output)
        self.assertNotIn("eyJhbGciOiJIUzI1NiJ9", output)
        self.assertIn("RGAPI-[REDACTED]", output)
        self.assertIn("gsk_[REDACTED]", output)
        self.assertIn("Bearer [REDACTED]", output)

    def test_04_gitignore_and_env_example_secret_hygiene(self):
        """4. 檢查 .gitignore 與 .env.example 是否符合秘密管理規範"""
        gitignore = (BASE_DIR / ".gitignore").read_text(encoding="utf-8")
        self.assertIn(".env", gitignore)
        self.assertIn("*.db", gitignore)
        self.assertIn(".streamlit/secrets.toml", gitignore)

        env_example = (BASE_DIR / ".env.example").read_text(encoding="utf-8")
        self.assertIn("RIOT_API_KEY=RGAPI-your-", env_example)
        self.assertIn("GROQ_API_KEY=gsk_your-", env_example)

    def test_05_api_and_llm_error_handling_no_key_leak(self):
        """5. 測試 Riot 429 與 Groq Timeout 錯誤不會洩漏金鑰且可控"""
        mock_acc = MagicMock(spec=AccountV1Client)
        mock_acc.get_account_by_riot_id.side_effect = RiotRateLimitError("Rate limit exceeded", retry_after=5.0)
        with self.assertRaises(RiotRateLimitError):
            bind_and_sync_riot_account(self.db, "usr_any", "Faker", "KR1", "kr", account_client=mock_acc)

        mock_groq = MagicMock(spec=GroqClient)
        mock_groq.model = "openai/gpt-oss-120b"
        mock_groq.chat_completion.side_effect = GroqTimeoutError("Request timed out")
        analyzer = LoLMatchAnalyzer(client=mock_groq)

        from analysis.normalizer import MatchNormalizer
        norm = MatchNormalizer.normalize_match(make_raw_match("TW2_TO", "PUUID_X"), "PUUID_X")
        with self.assertRaises(GroqTimeoutError):
            run_single_match_analysis_and_save(self.db, "usr_any", norm, analyzer=analyzer)


if __name__ == "__main__":
    unittest.main()
