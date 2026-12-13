"""
Phase 4 GroqCloud LLM 整合單元測試套件 (Mock-based Unit Tests)

本測試套件使用 unittest.mock 進行，完全不消耗真實 Groq API 額度。
涵蓋需求項目：
1. Groq Client 正常初始化
2. API Key 與模型設定正確讀取
3. 成功取得 LLM 回應
4. Authentication Error (401 / 403)
5. Rate Limit (429) 與 Retry-After 退避
6. Connection Error (網路連線失敗)
7. Server Error (5xx 重試與伺服器錯誤)
8. 空統計資料防禦處理 (LLMDataInsufficientError)
9. None 與 0 的資料區分 (Prompt 序列化驗證)
10. Prompt 正確帶入統計資料與有效樣本
11. 單場分析輸出格式驗證 (SingleMatchAnalysis)
12. 多場分析輸出格式驗證 (MultiMatchAnalysis)
13. 不合法 LLM 輸出處理 (LLMOutputValidationError)
14. 缺少必要欄位時的處理
15. 繁體中文分析指令存在性驗證
16. Markdown ```json 代碼區塊剝離解析驗證
17. 樣本數不足 5 場時的多場警示提示詞驗證
"""

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

# 將專案根目錄加入 sys.path
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

import requests
from config.settings import settings
from analysis.models import MatchStatistics, MultiMatchStatistics, NormalizedMatch, NormalizedParticipant
from llm.exceptions import (
    GroqApiError,
    GroqAuthenticationError,
    GroqConnectionError,
    GroqModelError,
    GroqRateLimitError,
    GroqServerError,
    GroqTimeoutError,
    LLMDataInsufficientError,
    LLMOutputValidationError,
)
from llm.groq_client import GroqClient
from llm.prompts import (
    SYSTEM_PROMPT_ANALYST,
    build_multi_match_prompt,
    build_single_match_prompt,
)
from llm.schemas import MultiMatchAnalysis, SingleMatchAnalysis
from llm.analyzer import LoLMatchAnalyzer, _extract_json_from_text


def create_mock_normalized_match(
    match_id: str = "TW2_888888",
    champion_name: str = "Ahri",
    position: str = "MIDDLE",
    win: bool = True,
    kills: int = 10,
    deaths: int = 2,
    assists: int = 8,
    cs: int = 220,
    damage: int = 28000,
) -> NormalizedMatch:
    """建立測試用 NormalizedMatch"""
    p = NormalizedParticipant(
        puuid="TARGET_PUUID",
        game_name="TestSummoner",
        tag_line="TW2",
        champion_id=103,
        champion_name=champion_name,
        team_id=100,
        position=position,
        win=win,
        kills=kills,
        deaths=deaths,
        assists=assists,
        total_damage_to_champions=damage,
        gold_earned=14000,
        cs=cs,
        vision_score=35,
    )
    return NormalizedMatch(
        match_id=match_id,
        game_duration=1800.0,
        game_mode="CLASSIC",
        game_type="MATCHED_GAME",
        queue_id=420,
        queue_name="Ranked Solo/Duo",
        is_ranked_solo=True,
        game_version="14.22.1",
        game_creation=1700000000000,
        game_end_timestamp=1700001800000,
        is_remake=False,
        player=p,
    )


class TestGroqClient(unittest.TestCase):
    """GroqClient 核心連線、認證與錯誤重試測試"""

    def setUp(self):
        self.mock_session = MagicMock(spec=requests.Session)
        self.client = GroqClient(
            api_key="gsk_valid_mock_key_1234567890",
            model="openai/gpt-oss-120b",
            timeout=10.0,
            max_retries=2,
            backoff_factor=0.01,
            session=self.mock_session,
        )

    def test_client_initialization_and_reading_settings(self):
        """1 & 2. 測試 Groq Client 初始化與預設讀取 settings 配置"""
        default_client = GroqClient()
        self.assertEqual(default_client.model, settings.GROQ_MODEL)
        self.assertIsNotNone(default_client.api_key)
        self.assertTrue(isinstance(default_client.timeout, (int, float)))

    def test_client_chat_completion_success(self):
        """3. 測試成功取得 LLM 回應"""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "choices": [
                {
                    "message": {
                        "content": '{"summary": "表現優異", "conclusion": "繼續保持"}'
                    }
                }
            ]
        }
        self.mock_session.post.return_value = mock_response

        messages = [{"role": "user", "content": "測試訊息"}]
        result = self.client.chat_completion(messages, json_mode=True)

        self.assertIn("表現優異", result)
        self.mock_session.post.assert_called_once()
        # 驗證 payload 中包含 response_format 為 json_object
        call_kwargs = self.mock_session.post.call_args[1]
        self.assertEqual(call_kwargs["json"]["response_format"], {"type": "json_object"})

    def test_client_authentication_error_401(self):
        """4. 測試 API Key 認證失敗 (HTTP 401)"""
        mock_resp = MagicMock()
        mock_resp.status_code = 401
        mock_resp.text = "Invalid API Key"
        self.mock_session.post.return_value = mock_resp

        with self.assertRaises(GroqAuthenticationError) as ctx:
            self.client.chat_completion([{"role": "user", "content": "hi"}])
        self.assertIn("401", str(ctx.exception))

    def test_client_unconfigured_api_key_raises_error(self):
        """測試未設定 API Key 時直接阻擋並拋出認證例外"""
        unconfigured_client = GroqClient(api_key="")
        with self.assertRaises(GroqAuthenticationError):
            unconfigured_client.chat_completion([{"role": "user", "content": "hi"}])

    def test_client_rate_limit_429_with_retry_after(self):
        """5. 測試 HTTP 429 速率限制並遵守 Retry-After 重試成功"""
        mock_429 = MagicMock()
        mock_429.status_code = 429
        mock_429.headers = {"Retry-After": "0.01"}
        mock_429.text = "Rate limit reached"

        mock_200 = MagicMock()
        mock_200.status_code = 200
        mock_200.json.return_value = {
            "choices": [{"message": {"content": '{"status": "ok"}'}}]
        }

        # 第一次 429，第二次 200
        self.mock_session.post.side_effect = [mock_429, mock_200]

        with patch("time.sleep") as mock_sleep:
            result = self.client.chat_completion([{"role": "user", "content": "hi"}])
            self.assertEqual(result, '{"status": "ok"}')
            self.assertEqual(self.mock_session.post.call_count, 2)
            mock_sleep.assert_called_with(0.01)

    def test_client_connection_error(self):
        """6. 測試網路連線失敗 (ConnectionError) 轉型為 GroqConnectionError"""
        self.mock_session.post.side_effect = requests.ConnectionError("DNS failure")

        with self.assertRaises(GroqConnectionError) as ctx:
            self.client.chat_completion([{"role": "user", "content": "hi"}])
        self.assertIn("無法連線至 Groq API 伺服器", str(ctx.exception))

    def test_client_server_error_5xx_exhaustion(self):
        """7. 測試 HTTP 5xx 伺服器錯誤重試耗盡後拋出 GroqServerError"""
        mock_503 = MagicMock()
        mock_503.status_code = 503
        mock_503.text = "Service Unavailable"
        self.mock_session.post.return_value = mock_503

        with patch("time.sleep"):
            with self.assertRaises(GroqServerError) as ctx:
                self.client.chat_completion([{"role": "user", "content": "hi"}])
            self.assertIn("503", str(ctx.exception))

    def test_client_timeout_error(self):
        """測試請求逾時轉型為 GroqTimeoutError"""
        self.mock_session.post.side_effect = requests.Timeout("Read timeout")

        with self.assertRaises(GroqTimeoutError) as ctx:
            self.client.chat_completion([{"role": "user", "content": "hi"}])
        self.assertIn("逾時", str(ctx.exception))

    def test_client_model_not_found_404(self):
        """測試模型不存在 (404) 拋出 GroqModelError"""
        mock_404 = MagicMock()
        mock_404.status_code = 404
        mock_404.text = "Model not found"
        self.mock_session.post.return_value = mock_404

        with self.assertRaises(GroqModelError) as ctx:
            self.client.chat_completion([{"role": "user", "content": "hi"}])
        self.assertIn("404", str(ctx.exception))


class TestPromptsAndDataIntegrity(unittest.TestCase):
    """Prompt 建構與數據完整性測試"""

    def setUp(self):
        self.match = create_mock_normalized_match()

    def test_prompt_traditional_chinese_directives_present(self):
        """15. 測試 System Prompt 包含嚴格之繁體中文與數據可信度規範"""
        self.assertIn("繁體中文", SYSTEM_PROMPT_ANALYST)
        self.assertIn("嚴禁捏造數據", SYSTEM_PROMPT_ANALYST)
        self.assertIn("不可自行重算", SYSTEM_PROMPT_ANALYST)
        self.assertIn("嚴格區分 0 與 null", SYSTEM_PROMPT_ANALYST)
        self.assertIn("overall_kda", SYSTEM_PROMPT_ANALYST)
        self.assertIn("match_average_kda", SYSTEM_PROMPT_ANALYST)

    def test_prompt_preserves_none_as_null_and_zero_as_zero(self):
        """9. 測試 Prompt 序列化中，真實 0 保持 0，缺失值保留為 null"""
        # 建立一場 kills=0 (真實 0) 但 vision_score=None (缺失) 的對戰
        p_missing = NormalizedParticipant(
            puuid="PUUID_ZERO_NONE",
            game_name="P",
            tag_line="TW",
            champion_id=1,
            champion_name="Annie",
            team_id=100,
            position="MIDDLE",
            win=False,
            kills=0,
            deaths=1,
            assists=0,
            cs=0,
            total_damage_to_champions=None,
            vision_score=None,
        )
        norm_match = NormalizedMatch(
            match_id="M_TEST",
            game_duration=1200.0,
            game_mode="CLASSIC",
            game_type="MATCHED",
            queue_id=420,
            queue_name="Ranked Solo/Duo",
            is_ranked_solo=True,
            game_version="14.22.1",
            game_creation=1700000000000,
            game_end_timestamp=1700001200000,
            is_remake=False,
            player=p_missing,
        )
        stats = MatchStatistics(
            match_id="M_TEST",
            queue_name="Ranked Solo/Duo",
            game_duration_minutes=20.0,
            win=False,
            champion_name="Annie",
            position="MIDDLE",
            kills=0,
            deaths=1,
            assists=0,
            kda=0.0,
            total_damage_to_champions=None,
            damage_per_minute=None,
            damage_share=None,
            cs=0,
            cs_per_minute=0.0,
            gold_earned=None,
            gold_per_minute=None,
            kill_participation=None,
            vision_score=None,
            vision_score_per_minute=None,
            wards_placed=None,
            wards_killed=None,
            data_quality_issues=["totalDamageDealtToChampions 欄位缺失"],
        )

        messages = build_single_match_prompt(norm_match, stats)
        user_msg = messages[1]["content"]

        # 驗證真實 0 保持 0
        self.assertIn('"kills": 0', user_msg)
        self.assertIn('"cs": 0', user_msg)
        # 驗證缺失值在 JSON 中為 null
        self.assertIn('"damage_to_champions": null', user_msg)
        self.assertIn('"vision_score": null', user_msg)
        self.assertIn("totalDamageDealtToChampions 欄位缺失", user_msg)

    def test_multi_match_prompt_embeds_valid_sample_counts_and_kda_definitions(self):
        """10. 測試多場 Prompt 正確帶入 valid_sample_counts 與雙重 KDA 定義"""
        multi_stats = MultiMatchStatistics(
            total_matches=3,
            wins=2,
            losses=1,
            win_rate=66.7,
            overall_kda=2.5,
            match_average_kda=3.2,
            average_kills=6.0,
            average_deaths=3.0,
            average_assists=8.0,
            average_cs=180.0,
            average_cs_per_minute=6.5,
            average_gold_earned=12000.0,
            average_damage_to_champions=22000.0,
            average_damage_per_minute=750.0,
            average_damage_share=24.5,
            average_kill_participation=55.0,
            average_vision_score=28.0,
            valid_sample_counts={"total_matches": 3, "kills": 3, "damage": 2, "vision": 3},
            sample_notice="少於 5 場",
        )
        messages = build_multi_match_prompt(multi_stats)
        user_msg = messages[1]["content"]

        self.assertIn('"overall_kda": 2.5', user_msg)
        self.assertIn('"match_average_kda": 3.2', user_msg)
        self.assertIn('"valid_sample_counts"', user_msg)
        # 17. 驗證少於 5 場時加入警語提示
        self.assertIn("樣本數明顯偏小", user_msg)


class TestSchemasAndExtraction(unittest.TestCase):
    """Schema 驗證與 JSON 萃取解析測試"""

    def test_single_match_analysis_schema_validation(self):
        """11. 測試單場分析結構驗證與成功建立"""
        valid_dict = {
            "match_id": "TW2_123",
            "champion_name": "Ahri",
            "position": "MIDDLE",
            "win": True,
            "summary": "中期遊走發揮出色，主導團隊勝利。",
            "strengths": ["分均傷害達到 850，高於同段位平均", "0 死亡，發揮極佳走位"],
            "weaknesses": ["前期補兵稍顯落後"],
            "key_observations": ["傷害佔比高達 32.5%"],
            "recommendations": ["可加強前期兵線控制"],
            "data_limitations": [],
            "conclusion": "整體表現十分亮眼。",
        }
        analysis = SingleMatchAnalysis.from_dict(valid_dict)
        self.assertEqual(analysis.match_id, "TW2_123")
        self.assertEqual(len(analysis.strengths), 2)
        self.assertEqual(analysis.conclusion, "整體表現十分亮眼。")
        self.assertEqual(analysis.to_dict()["win"], True)

    def test_multi_match_analysis_schema_validation(self):
        """12. 測試多場分析結構驗證與成功建立"""
        valid_multi_dict = {
            "total_matches": 10,
            "win_rate": 70.0,
            "overall_kda": 3.45,
            "match_average_kda": 3.8,
            "summary": "近期競技發揮穩健，勝率優秀。",
            "strengths": ["穩定獲得團隊最高傷害佔比", "視野得分持續維持在 1.2/min 以上"],
            "weaknesses": ["劣勢局逆風發育效率較低"],
            "key_observations": ["使用阿璃時維持 80% 勝率"],
            "champion_insights": ["阿璃掌握度明顯高於其他英雄"],
            "position_insights": ["在中路發揮最具壓制力"],
            "recommendations": ["可進一步拓寬英雄池"],
            "data_limitations": ["已篩選 Ranked Solo/Duo 場次"],
            "conclusion": "具備強大上分潛力。",
        }
        multi_analysis = MultiMatchAnalysis.from_dict(valid_multi_dict)
        self.assertEqual(multi_analysis.total_matches, 10)
        self.assertEqual(multi_analysis.overall_kda, 3.45)
        self.assertEqual(multi_analysis.match_average_kda, 3.8)
        self.assertEqual(len(multi_analysis.champion_insights), 1)

    def test_schema_missing_required_fields_raises_validation_error(self):
        """14. 測試缺少必要欄位時拋出 LLMOutputValidationError"""
        missing_summary = {
            "match_id": "TW2_123",
            # 缺少 summary
            "strengths": ["強項"],
            "weaknesses": ["弱項"],
            "key_observations": ["觀察"],
            "recommendations": ["建議"],
            "conclusion": "總結",
        }
        with self.assertRaises(LLMOutputValidationError):
            SingleMatchAnalysis.from_dict(missing_summary)

        empty_strengths = {
            "summary": "摘要",
            "strengths": [],  # 至少需 1 項
            "weaknesses": ["弱項"],
            "key_observations": ["觀察"],
            "recommendations": ["建議"],
            "conclusion": "總結",
        }
        with self.assertRaises(LLMOutputValidationError):
            SingleMatchAnalysis.from_dict(empty_strengths)

    def test_extract_json_from_markdown_block(self):
        """13 & 16. 測試自 Markdown ```json 區塊中剝離並正確解析 JSON"""
        markdown_text = """這是一段開頭的說明文字
```json
{
  "summary": "成功萃取",
  "strengths": ["解析正常"],
  "weaknesses": ["無"],
  "key_observations": ["格式乾淨"],
  "recommendations": ["維持現狀"],
  "conclusion": "完成"
}
```
結尾還有贅字"""
        extracted = _extract_json_from_text(markdown_text)
        self.assertEqual(extracted["summary"], "成功萃取")
        self.assertEqual(extracted["strengths"], ["解析正常"])

    def test_extract_json_invalid_format_raises_error(self):
        """測試完全無效字串拋出 LLMOutputValidationError"""
        with self.assertRaises(LLMOutputValidationError):
            _extract_json_from_text("這只是一段文字，完全沒有 JSON 物件。")


class TestLoLMatchAnalyzer(unittest.TestCase):
    """LoLMatchAnalyzer 整合分析器端到端 (Mocked) 測試"""

    def setUp(self):
        self.mock_client = MagicMock(spec=GroqClient)
        self.analyzer = LoLMatchAnalyzer(client=self.mock_client)
        self.match = create_mock_normalized_match()

    def test_empty_data_raises_insufficient_error(self):
        """8. 測試空資料或無效對戰拋出 LLMDataInsufficientError"""
        with self.assertRaises(LLMDataInsufficientError):
            self.analyzer.analyze_single_match(None)  # type: ignore

        with self.assertRaises(LLMDataInsufficientError):
            self.analyzer.analyze_multi_match([])

    def test_analyze_single_match_success(self):
        """單場分析整合呼叫與 Schema 產生流程測試"""
        mock_output = {
            "match_id": self.match.match_id,
            "champion_name": "Ahri",
            "position": "MIDDLE",
            "win": True,
            "summary": "對線壓制，中期帶領節奏。",
            "strengths": ["分均傷害 933，打出高額會戰輸出"],
            "weaknesses": ["插眼數量稍嫌偏少"],
            "key_observations": ["對局時長 30 分鐘，KDA 高達 9.0"],
            "recommendations": ["建議回城多補控制守衛"],
            "data_limitations": [],
            "conclusion": "實至名歸的 MVP 級表現。",
        }
        self.mock_client.chat_completion.return_value = json.dumps(mock_output, ensure_ascii=False)

        res = self.analyzer.analyze_single_match(self.match)

        self.assertIsInstance(res, SingleMatchAnalysis)
        self.assertEqual(res.match_id, self.match.match_id)
        self.assertEqual(res.champion_name, "Ahri")
        self.assertEqual(res.conclusion, "實至名歸的 MVP 級表現。")
        self.mock_client.chat_completion.assert_called_once()

    def test_analyze_multi_match_success(self):
        """多場分析整合呼叫與 Schema 產生流程測試"""
        mock_multi_output = {
            "total_matches": 5,
            "win_rate": 80.0,
            "overall_kda": 4.12,
            "match_average_kda": 4.5,
            "summary": "近 5 場中路發揮極度穩健。",
            "strengths": ["高參戰率與持續輸出能力"],
            "weaknesses": ["視野布控仍有上升空間"],
            "key_observations": ["平均分均吃兵達到 7.3"],
            "champion_insights": ["阿璃熟練度高"],
            "position_insights": ["在中路具備穩定影響力"],
            "recommendations": ["持續保持節奏掌握"],
            "data_limitations": ["樣本為最近 5 場積分賽"],
            "conclusion": "極具威脅的中路好手。",
        }
        self.mock_client.chat_completion.return_value = json.dumps(mock_multi_output, ensure_ascii=False)

        m1 = self.match
        m2 = create_mock_normalized_match(match_id="TW2_2", win=False)
        res = self.analyzer.analyze_multi_match([m1, m2])

        self.assertIsInstance(res, MultiMatchAnalysis)
        self.assertEqual(res.total_matches, 2)  # fallback 採用真實 match 清單長度
        self.assertEqual(res.win_rate, 50.0)    # fallback 採用真實勝率
        self.assertEqual(res.conclusion, "極具威脅的中路好手。")
        self.mock_client.chat_completion.assert_called_once()


class TestGroundingAndComparisonGuards(unittest.TestCase):
    """分析可信度、未提供基準比較防禦與結構化/自然語言分層測試"""

    def test_prompt_forbids_unprovided_external_benchmarks(self):
        """1. 測試 Prompt 明確禁止使用未提供的外部比較基準"""
        self.assertIn("嚴格禁止未提供基準之外部比較", SYSTEM_PROMPT_ANALYST)
        self.assertIn("嚴禁自行引入輸入資料中不存在的外部平均值", SYSTEM_PROMPT_ANALYST)
        self.assertIn("中路常見 8~9 CS/min", SYSTEM_PROMPT_ANALYST)

    def test_prompt_forbids_claiming_above_below_general_standards_without_benchmark(self):
        """2. 測試沒有參考基準時，不應要求 AI 判定高於或低於一般水準"""
        self.assertIn("不得自行宣稱某項數據「高於或低於一般玩家、特定位置或特定段位的標準」", SYSTEM_PROMPT_ANALYST)

        match = create_mock_normalized_match()
        from analysis.calculator import MatchCalculator
        stats = MatchCalculator.calculate_single_match(match)
        messages = build_single_match_prompt(match, stats)
        user_msg = messages[1]["content"]

        self.assertIn("未提供", user_msg)
        self.assertIn("嚴禁宣稱玩家數值「高於或低於一般/中路常見水準」", user_msg)
        self.assertNotIn("高於標準的部分", user_msg)

    def test_prompt_allows_relative_comparison_only_with_provided_benchmarks(self):
        """3. 測試有提供參考基準時，才允許進行相對比較"""
        self.assertIn("只有在輸入資料明確提供比較基準時", SYSTEM_PROMPT_ANALYST)
        self.assertIn("傷害佔比", SYSTEM_PROMPT_ANALYST)
        self.assertIn("不同英雄之間的相對差異", build_multi_match_prompt(
            MultiMatchStatistics(
                total_matches=2, wins=1, losses=1, win_rate=50.0
            )
        )[1]["content"])

    def test_schema_distinguishes_structured_facts_from_natural_language_and_audits_grounding(self):
        """4. 測試結構化事實鎖定與自然語言文字幻覺審計"""
        # 情況 A: LLM 在結構化欄位回傳錯誤場次(99)且在自然語言中引入「低於中路常見 8~9」
        ungrounded_payload = {
            "total_matches": 99,
            "win_rate": 99.9,
            "overall_kda": 50.0,
            "match_average_kda": 50.0,
            "summary": "共打了 99 場，但 CS/min 6.94 低於中路常見 8~9 水準。",
            "strengths": ["表現亮眼"],
            "weaknesses": ["補兵低於一般玩家的水準"],
            "key_observations": ["勝率 99.9%"],
            "recommendations": ["練習補兵"],
            "data_limitations": [],
            "conclusion": "總結",
        }
        # 傳入真實 Python 統計結果 (2 場, 50% 勝率, KDA 4.0)
        analysis = MultiMatchAnalysis.from_dict(
            data=ungrounded_payload,
            fallback_total_matches=2,
            fallback_win_rate=50.0,
            fallback_overall_kda=4.0,
            fallback_match_average_kda=4.5,
        )

        # 結構化欄位必須 100% 鎖定為 Python 真實數據，不受 LLM 錯誤輸出影響
        self.assertEqual(analysis.total_matches, 2)
        self.assertEqual(analysis.win_rate, 50.0)
        self.assertEqual(analysis.overall_kda, 4.0)
        self.assertEqual(analysis.match_average_kda, 4.5)

        # 自然語言欄位保留 LLM 生成文字，同時觸發 grounding_warnings 審計警語
        self.assertGreater(len(analysis.grounding_warnings), 0)
        self.assertTrue(any("疑似引用未提供外部基準" in w for w in analysis.grounding_warnings))

        # 情況 B: 合規表述（「由於目前沒有提供參考基準，無法單憑此數據判定」）不應誤報
        grounded_payload = {
            "summary": "本場 CS/min 為 6.94。由於目前沒有提供同位置的參考基準，無法單憑此數據判定是否低於一般中路水準。",
            "strengths": ["傷害佔比達 32.4%，為隊伍主要輸出"],
            "weaknesses": ["CS/min 為 6.94"],
            "key_observations": ["擊殺參與率 66.7%"],
            "recommendations": ["可將提升補刀效率作為練習目標"],
            "data_limitations": ["未提供同段位參考基準"],
            "conclusion": "表現良好",
        }
        clean_analysis = SingleMatchAnalysis.from_dict(grounded_payload)
        self.assertEqual(len(clean_analysis.grounding_warnings), 0)


if __name__ == "__main__":
    unittest.main()
