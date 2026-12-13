"""
Phase 4 獨立真實 Groq API 整合測試腳本 (Standalone Real Groq API Test)

用途：
- 供開發者手動獨立驗證本機 .env 中的真實 GROQ_API_KEY 與 GROQ_MODEL 是否能成功呼叫 GroqCloud
- 驗證真實 LLM 能否產生符合 Schema 的繁體中文單場分析報告
- 本腳本為獨立工具，不屬於一般預設單元測試套件

執行方式：
    python tests/test_real_groq.py
"""

import json
import sys
import time
from pathlib import Path

# 將專案根目錄加入 sys.path
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from config.settings import settings
from analysis.models import NormalizedMatch, NormalizedParticipant
from llm.analyzer import LoLMatchAnalyzer
from llm.groq_client import GroqClient
from llm.exceptions import (
    GroqAuthenticationError,
    GroqModelError,
    GroqRateLimitError,
    GroqServerError,
    GroqTimeoutError,
    LLMOutputValidationError,
)


def run_real_groq_test():
    print("=================================================================")
    print("          LoL AI Analyst - Phase 4 真實 Groq API 整合測試        ")
    print("=================================================================")

    # 1. 檢查設定
    print("\n[步驟 1/3] 檢查 Groq 設定...")
    if not settings.is_groq_api_configured:
        print("❌ 錯誤：未在 .env 中偵測到有效的 GROQ_API_KEY。")
        print("請確認根目錄之 .env 已填寫 GROQ_API_KEY=gsk_... 並重新執行。")
        return False

    masked_key = settings.mask_key(settings.GROQ_API_KEY)
    print(f"✅ GROQ_API_KEY 已載入 (安全預覽: {masked_key})")
    print(f"✅ 配置模型: {settings.GROQ_MODEL}")

    # 2. 測試極簡連線握手
    print("\n[步驟 2/3] 測試 Groq API 極簡連線握手...")
    client = GroqClient(timeout=20.0)

    start_time = time.time()
    try:
        handshake_messages = [
            {"role": "system", "content": "你是一位 AI 助理。請以繁體中文簡短回答。"},
            {"role": "user", "content": "請只回覆五個字：「連線測試成功」。"},
        ]
        handshake_resp = client.chat_completion(handshake_messages, json_mode=False, max_tokens=100)
        elapsed = time.time() - start_time
        print(f"✅ 連線握手成功 (耗時: {elapsed:.2f} 秒)")
        print(f"✅ 模型回覆內容: {handshake_resp}")
    except GroqAuthenticationError as e:
        print(f"❌ 認證失敗: {e}")
        return False
    except GroqModelError as e:
        print(f"❌ 模型名稱錯誤或未開放: {e}")
        return False
    except GroqRateLimitError as e:
        print(f"❌ 觸發速率限制: {e}")
        return False
    except Exception as e:
        print(f"❌ 連線異常: {type(e).__name__} - {e}")
        return False

    # 3. 測試真實單場對戰戰術覆盤分析
    print("\n[步驟 3/3] 發送模擬單場對戰數據進行真實 AI 戰術覆盤分析...")

    mock_participant = NormalizedParticipant(
        puuid="MOCK_REAL_TEST_PUUID",
        game_name="測試召喚師",
        tag_line="TW2",
        champion_id=103,
        champion_name="Ahri",
        team_id=100,
        position="MIDDLE",
        win=True,
        kills=9,
        deaths=1,
        assists=11,
        total_damage_to_champions=27500,
        gold_earned=14200,
        cs=215,
        vision_score=36,
    )

    mock_match = NormalizedMatch(
        match_id="TW2_REAL_TEST_001",
        game_duration=1860.0,  # 31 分鐘
        game_mode="CLASSIC",
        game_type="MATCHED_GAME",
        queue_id=420,
        queue_name="Ranked Solo/Duo",
        is_ranked_solo=True,
        game_version="14.22.1",
        game_creation=1700000000000,
        game_end_timestamp=1700001860000,
        is_remake=False,
        player=mock_participant,
        team_total_kills=30,
        team_total_damage_to_champions=85000,
    )

    analyzer = LoLMatchAnalyzer(client=client)

    analysis_start = time.time()
    try:
        analysis_result = analyzer.analyze_single_match(mock_match)
        analysis_elapsed = time.time() - analysis_start

        print(f"✅ 真實 AI 覆盤分析成功完成！ (耗時: {analysis_elapsed:.2f} 秒)")
        print("\n=================================================================")
        print("                     AI 戰術分析報告成果展示                      ")
        print("=================================================================")
        print(f"【對戰識別碼】：{analysis_result.match_id}")
        print(f"【使用英雄/位置】：{analysis_result.champion_name} ({analysis_result.position}) - {'勝場' if analysis_result.win else '敗場'}")
        print(f"\n【整體摘要】：\n{analysis_result.summary}")
        
        print("\n【表現優勢 (Strengths)】：")
        for s in analysis_result.strengths:
            print(f"  ● {s}")

        print("\n【需要改善 (Weaknesses)】：")
        for w in analysis_result.weaknesses:
            print(f"  ● {w}")

        print("\n【關鍵數據觀察 (Key Observations)】：")
        for obs in analysis_result.key_observations:
            print(f"  ● {obs}")

        print("\n【實戰改進建議 (Recommendations)】：")
        for r in analysis_result.recommendations:
            print(f"  ● {r}")

        if analysis_result.data_limitations:
            print("\n【資料限制說明 (Data Limitations)】：")
            for lim in analysis_result.data_limitations:
                print(f"  ● {lim}")

        print(f"\n【總結評語】：\n{analysis_result.conclusion}")

        # 4. 測試真實多場比賽綜合趨勢分析
        print("\n[步驟 4/4] 發送多場對戰統計數據進行真實 AI 綜合趨勢分析...")
        mock_match_2 = NormalizedMatch(
            match_id="TW2_REAL_TEST_002",
            game_duration=1500.0,  # 25 分鐘
            game_mode="CLASSIC",
            game_type="MATCHED_GAME",
            queue_id=420,
            queue_name="Ranked Solo/Duo",
            is_ranked_solo=True,
            game_version="14.22.1",
            game_creation=1700000000000,
            game_end_timestamp=1700001500000,
            is_remake=False,
            player=NormalizedParticipant(
                puuid="MOCK_REAL_TEST_PUUID",
                game_name="測試召喚師",
                tag_line="TW2",
                champion_id=103,
                champion_name="Ahri",
                team_id=100,
                position="MIDDLE",
                win=False,
                kills=3,
                deaths=4,
                assists=5,
                total_damage_to_champions=18000,
                gold_earned=9800,
                cs=160,
                vision_score=24,
            ),
        )

        multi_start = time.time()
        multi_result = analyzer.analyze_multi_match([mock_match, mock_match_2])
        multi_elapsed = time.time() - multi_start

        print(f"✅ 真實 AI 多場綜合趨勢分析成功完成！ (耗時: {multi_elapsed:.2f} 秒)")
        print("\n=================================================================")
        print("                 AI 多場綜合趨勢分析報告成果展示                  ")
        print("=================================================================")
        print(f"【總對局數】：{multi_result.total_matches} 場 (勝率: {multi_result.win_rate}%)")
        print(f"【整體累積 KDA (overall_kda)】：{multi_result.overall_kda}")
        print(f"【每場算術平均 KDA (match_average_kda)】：{multi_result.match_average_kda}")
        print(f"\n【整體摘要】：\n{multi_result.summary}")
        print("\n【穩定發揮優勢 (Strengths)】：")
        for s in multi_result.strengths:
            print(f"  ● {s}")
        print("\n【反覆出現問題 (Weaknesses)】：")
        for w in multi_result.weaknesses:
            print(f"  ● {w}")
        print("\n【英雄池解析 (Champion Insights)】：")
        for c in multi_result.champion_insights:
            print(f"  ● {c}")
        print("\n【重點改進方向 (Recommendations)】：")
        for r in multi_result.recommendations:
            print(f"  ● {r}")
        if multi_result.data_limitations:
            print("\n【資料與樣本限制 (Data Limitations)】：")
            for lim in multi_result.data_limitations:
                print(f"  ● {lim}")
        print(f"\n【成長總結】：\n{multi_result.conclusion}")

        print("=================================================================")
        print("✅ Phase 4 真實 Groq API (單場 + 多場) 整合測試全數通過！")
        return True

    except LLMOutputValidationError as e:
        print(f"❌ LLM 輸出驗證失敗: {e}")
        return False
    except Exception as e:
        print(f"❌ 覆盤分析發生異常: {type(e).__name__} - {e}")
        return False


if __name__ == "__main__":
    success = run_real_groq_test()
    sys.exit(0 if success else 1)
