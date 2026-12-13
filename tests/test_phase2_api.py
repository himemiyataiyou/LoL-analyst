"""
Phase 2 Riot Games API 客戶端單元測試

使用 Mock 模擬 HTTP 各種狀態碼 (200, 401, 403, 404, 429, 500)，
驗證 Account-V1、Match-V5、獨立 Routing、重試退避、Retry-After 與快取機制。
不需消耗真實 API Key 或進行真實連網。
"""

import sys
import unittest
from unittest.mock import MagicMock, patch
from pathlib import Path

# 將專案根目錄加入 sys.path
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from config.settings import settings
from api.exceptions import (
    RiotAuthenticationError,
    RiotNotFoundError,
    RiotRateLimitError,
    RiotServerError,
    RiotTimeoutError,
)
from api.cache import MatchCache
from api.account_v1 import AccountV1Client
from api.match_v5 import MatchV5Client


class TestRiotApiRouting(unittest.TestCase):
    """驗證補充要求 #1：Routing 設定與獨立性"""

    def test_routing_independence(self):
        # 台服 TW2
        self.assertEqual(settings.get_account_region("tw2"), "asia")
        self.assertEqual(settings.get_match_region("tw2"), "sea")
        self.assertNotEqual(settings.get_account_region("tw2"), settings.get_match_region("tw2"))
        self.assertEqual(settings.get_account_base_url("tw2"), "https://asia.api.riotgames.com")
        self.assertEqual(settings.get_match_base_url("tw2"), "https://sea.api.riotgames.com")

        # 韓服 KR
        self.assertEqual(settings.get_account_region("kr"), "asia")
        self.assertEqual(settings.get_match_region("kr"), "asia")
        self.assertEqual(settings.get_account_base_url("kr"), "https://asia.api.riotgames.com")
        self.assertEqual(settings.get_match_base_url("kr"), "https://asia.api.riotgames.com")


class TestAccountV1Client(unittest.TestCase):
    """驗證 Account-V1 客戶端"""

    def setUp(self):
        self.mock_session = MagicMock()
        self.client = AccountV1Client(api_key="RGAPI-test-dummy-key", session=self.mock_session)

    def test_get_account_by_riot_id_success(self):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "puuid": "dummy-puuid-12345",
            "gameName": "Faker",
            "tagLine": "KR1"
        }
        self.mock_session.request.return_value = mock_response

        data = self.client.get_account_by_riot_id("Faker", "KR1", platform="tw2")

        # 驗證返回結果
        self.assertEqual(data["puuid"], "dummy-puuid-12345")
        self.assertEqual(data["gameName"], "Faker")

        # 驗證請求使用了 asia 路由與 X-Riot-Token
        args, kwargs = self.mock_session.request.call_args
        self.assertIn("https://asia.api.riotgames.com/riot/account/v1/accounts/by-riot-id/Faker/KR1", kwargs["url"])
        self.assertEqual(kwargs["headers"]["X-Riot-Token"], "RGAPI-test-dummy-key")

    def test_get_account_not_found_404(self):
        mock_response = MagicMock()
        mock_response.status_code = 404
        mock_response.text = "Not found"
        self.mock_session.request.return_value = mock_response

        with self.assertRaises(RiotNotFoundError):
            self.client.get_account_by_riot_id("NonExistentPlayer", "0000", platform="tw2")

    def test_get_account_auth_error_401(self):
        mock_response = MagicMock()
        mock_response.status_code = 401
        mock_response.text = "Unauthorized"
        self.mock_session.request.return_value = mock_response

        with self.assertRaises(RiotAuthenticationError):
            self.client.get_account_by_riot_id("Player", "TW2", platform="tw2")


class TestMatchV5Client(unittest.TestCase):
    """驗證 Match-V5 客戶端、獨立 sea/asia 路由與快取"""

    def setUp(self):
        self.mock_session = MagicMock()
        self.cache = MatchCache(max_size=50)
        self.client = MatchV5Client(
            api_key="RGAPI-test-dummy-key",
            cache=self.cache,
            session=self.mock_session
        )

    def test_match_v5_routing_tw2_uses_sea(self):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = ["TW2_1001", "TW2_1002"]
        self.mock_session.request.return_value = mock_response

        match_ids = self.client.get_match_ids_by_puuid("dummy-puuid", platform="tw2", count=5)
        self.assertEqual(match_ids, ["TW2_1001", "TW2_1002"])

        args, kwargs = self.mock_session.request.call_args
        self.assertTrue(kwargs["url"].startswith("https://sea.api.riotgames.com/lol/match/v5/matches/by-puuid/"))

    def test_match_v5_routing_kr_uses_asia(self):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = ["KR_2001"]
        self.mock_session.request.return_value = mock_response

        match_ids = self.client.get_match_ids_by_puuid("dummy-puuid", platform="kr")
        self.assertEqual(match_ids, ["KR_2001"])

        args, kwargs = self.mock_session.request.call_args
        self.assertTrue(kwargs["url"].startswith("https://asia.api.riotgames.com/lol/match/v5/matches/by-puuid/"))

    def test_match_cache_avoids_repeated_requests(self):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"metadata": {"matchId": "TW2_999"}, "info": {"gameDuration": 1800}}
        self.mock_session.request.return_value = mock_response

        # 第一次查詢：應觸發網路請求 (Cache Miss)
        detail1 = self.client.get_match_detail("TW2_999", platform="tw2")
        self.assertEqual(detail1["metadata"]["matchId"], "TW2_999")
        self.assertEqual(self.mock_session.request.call_count, 1)

        # 第二次查詢同場比賽：應直接讀取快取 (Cache Hit)，call_count 保持為 1
        detail2 = self.client.get_match_detail("TW2_999", platform="tw2")
        self.assertEqual(detail2["metadata"]["matchId"], "TW2_999")
        self.assertEqual(self.mock_session.request.call_count, 1)


class TestRetryAndRateLimit(unittest.TestCase):
    """驗證 429 Retry-After 與 5xx 指數退避重試"""

    @patch("time.sleep", return_value=None)
    def test_429_retry_after_respected(self, mock_sleep):
        mock_session = MagicMock()
        client = MatchV5Client(
            api_key="RGAPI-test-dummy-key",
            session=mock_session,
            max_retries=2,
            backoff_factor=1.0
        )

        resp_429 = MagicMock()
        resp_429.status_code = 429
        resp_429.headers = {"Retry-After": "2"}
        resp_429.text = "Rate limit exceeded"

        resp_200 = MagicMock()
        resp_200.status_code = 200
        resp_200.json.return_value = ["MATCH_01"]

        # 第一次回傳 429，第二次回傳 200
        mock_session.request.side_effect = [resp_429, resp_200]

        result = client.get_match_ids_by_puuid("test-puuid", platform="kr")
        self.assertEqual(result, ["MATCH_01"])
        self.assertEqual(mock_session.request.call_count, 2)
        # 驗證 time.sleep 呼叫時確實等待了 Retry-After 的 2 秒
        mock_sleep.assert_called_with(2)

    @patch("time.sleep", return_value=None)
    def test_5xx_exponential_backoff_retry(self, mock_sleep):
        mock_session = MagicMock()
        client = MatchV5Client(
            api_key="RGAPI-test-dummy-key",
            session=mock_session,
            max_retries=2,
            backoff_factor=1.0
        )

        resp_503 = MagicMock()
        resp_503.status_code = 503
        resp_503.text = "Service Unavailable"

        resp_200 = MagicMock()
        resp_200.status_code = 200
        resp_200.json.return_value = ["MATCH_RETRY_OK"]

        mock_session.request.side_effect = [resp_503, resp_200]

        result = client.get_match_ids_by_puuid("test-puuid", platform="kr")
        self.assertEqual(result, ["MATCH_RETRY_OK"])
        self.assertEqual(mock_session.request.call_count, 2)
        # 驗證退避重試等待時間: 1.0 * (2 ** 0) = 1.0 秒
        mock_sleep.assert_called_with(1.0)


if __name__ == "__main__":
    unittest.main()
