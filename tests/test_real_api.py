"""
Phase 2 真實 API 整合測試 (Real API Integration Test)

本測試專門用於驗證本機 .env 中設定之真實 API 金鑰與既有 Client 實作之連線能力：
1. Riot Account-V1: 查詢真實 Riot ID (ライライライ#辞めてよ) 解析為 PUUID
2. Riot Match-V5: 透過 PUUID 取得近期比賽清單，並抓取單場比賽詳情與定位玩家參與者資料
3. GroqCloud API: 呼叫指定模型進行極簡連線握手

安全規範：
- 嚴禁在程式碼、終端機或日誌輸出真實 API Key 或完整 PUUID
- 不使用 Mock，完全進行真實網路呼叫
"""

import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import requests

# 將專案根目錄加入 sys.path
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from config.settings import settings
from api.account_v1 import AccountV1Client
from api.match_v5 import MatchV5Client
from api.exceptions import (
    RiotApiError,
    RiotAuthenticationError,
    RiotNotFoundError,
    RiotRateLimitError,
    RiotServerError,
    RiotTimeoutError,
)
from utils.logger import get_logger

logger = get_logger("real_api_test")


def mask_puuid(puuid: str) -> str:
    """遮蔽 PUUID 避免完整輸出至日誌或終端機"""
    if not puuid or len(puuid) <= 12:
        return "********"
    return f"{puuid[:6]}...{puuid[-6:]}"


class RealApiIntegrationTester:
    """真實 API 整合測試執行器"""

    def __init__(self, target_game_name: str = "ライライライ", target_tag_line: str = "辞めてよ"):
        self.game_name = target_game_name
        self.tag_line = target_tag_line
        self.puuid: Optional[str] = None
        self.results: Dict[str, str] = {}
        self.errors: Dict[str, str] = {}
        self.match_platform_used: Optional[str] = None

    def test_riot_key_loading(self) -> bool:
        """測試 1: 驗證 Riot API Key 載入"""
        print("\n--- [1/8] 驗證 Riot API Key 載入狀態 ---")
        if settings.is_riot_api_configured:
            print(f"✅ Riot API Key 已正確載入 (安全遮蔽預覽: {settings.mask_key(settings.RIOT_API_KEY)})")
            self.results["Riot API Key 載入"] = "PASS"
            return True
        else:
            err = "Riot API Key 未設定或仍為範例佔位符號，請確認 .env 設定。"
            print(f"❌ {err}")
            self.results["Riot API Key 載入"] = "FAIL"
            self.errors["Riot API Key 載入"] = err
            return False

    def test_account_v1(self) -> bool:
        """測試 2 & 3: 透過 Account-V1 查詢 Riot ID 並解析 PUUID"""
        print(f"\n--- [2/8 & 3/8] 測試 Account-V1: 查詢 {self.game_name}#{self.tag_line} ---")
        client = AccountV1Client()

        # 預設平台 TW2 映射之 Account-V1 Regional Routing 為 asia
        account_region = settings.get_account_region(settings.RIOT_DEFAULT_PLATFORM)
        print(f"使用的 Account Regional Routing: {account_region} ({settings.get_account_base_url()})")

        try:
            account_data = client.get_account_by_riot_id(
                self.game_name,
                self.tag_line,
                platform=settings.RIOT_DEFAULT_PLATFORM,
            )

            puuid = account_data.get("puuid")
            returned_game_name = account_data.get("gameName")
            returned_tag_line = account_data.get("tagLine")

            if not puuid:
                err = "Account-V1 回應成功但未包含 puuid 欄位。"
                print(f"❌ {err}")
                self.results["Account-V1 真實連線"] = "PASS"
                self.results["Riot ID → PUUID"] = "FAIL"
                self.errors["Riot ID → PUUID"] = err
                return False

            self.puuid = puuid
            print(f"✅ Account-V1 連線成功 (HTTP 200)")
            print(f"✅ 成功解析帳號資訊: {returned_game_name}#{returned_tag_line}")
            print(f"✅ 成功取得 PUUID (安全遮蔽): {mask_puuid(puuid)}")

            self.results["Account-V1 真實連線"] = "PASS"
            self.results["Riot ID → PUUID"] = "PASS"
            return True

        except RiotAuthenticationError as e:
            err = f"Riot API 認證失敗 ({e.status_code})：請確認 API Key 是否有效或過期。"
            print(f"❌ {err}")
            self.results["Account-V1 真實連線"] = "FAIL"
            self.results["Riot ID → PUUID"] = "FAIL"
            self.errors["Account-V1 真實連線"] = err
            return False
        except RiotNotFoundError as e:
            err = f"Riot ID 未找到 (404)：無法於 {account_region} 節點找到 {self.game_name}#{self.tag_line}。"
            print(f"❌ {err}")
            self.results["Account-V1 真實連線"] = "FAIL"
            self.results["Riot ID → PUUID"] = "FAIL"
            self.errors["Account-V1 真實連線"] = err
            return False
        except Exception as e:
            err = f"Account-V1 查詢失敗: {type(e).__name__} - {str(e)}"
            print(f"❌ {err}")
            self.results["Account-V1 真實連線"] = "FAIL"
            self.results["Riot ID → PUUID"] = "FAIL"
            self.errors["Account-V1 真實連線"] = err
            return False

    def test_match_v5(self) -> Tuple[bool, bool, bool]:
        """測試 4, 5, 6: Match-V5 比賽清單、比賽詳情與玩家參與者定位"""
        print("\n--- [4/8 ~ 6/8] 測試 Match-V5 查詢比賽資料 ---")
        if not self.puuid:
            err = "前置步驟未取得 PUUID，略過 Match-V5 測試。"
            print(f"⚠️ {err}")
            self.results["Match-V5 比賽清單"] = "FAIL"
            self.results["Match-V5 比賽詳情"] = "FAIL"
            self.results["玩家參與者資料定位"] = "FAIL"
            self.errors["Match-V5"] = err
            return False, False, False

        client = MatchV5Client()
        
        # 優先嘗試設定之預設平台 (例如 tw2: sea)，若為空則檢查日服 (jp1: asia)
        platforms_to_try = [settings.RIOT_DEFAULT_PLATFORM]
        if "jp1" not in platforms_to_try:
            platforms_to_try.append("jp1")

        match_ids: List[str] = []
        selected_platform = settings.RIOT_DEFAULT_PLATFORM

        for plat in platforms_to_try:
            match_region = settings.get_match_region(plat)
            base_url = settings.get_match_base_url(plat)
            print(f"嘗試透過平台代碼 [{plat}] (Match Regional Routing: {match_region}, URL: {base_url}) 查詢近期比賽 (count=5)...")
            try:
                ids = client.get_match_ids_by_puuid(self.puuid, platform=plat, count=5)
                if ids:
                    match_ids = ids
                    selected_platform = plat
                    self.match_platform_used = plat
                    print(f"✅ 成功於 [{plat} / {match_region}] 取得比賽清單，場數: {len(ids)}")
                    print(f"   近期比賽 ID 範例: {ids[:3]}")
                    break
                else:
                    print(f"ℹ️ 平台 [{plat}] 查詢成功但該節點近期對戰紀錄為空，嘗試下一節點...")
            except Exception as e:
                print(f"⚠️ 平台 [{plat}] 查詢時發生錯誤: {type(e).__name__} - {str(e)}")

        if not match_ids:
            err = f"Match-V5 查詢近期比賽清單為空或失敗 (嘗試平台: {platforms_to_try})。"
            print(f"❌ {err}")
            self.results["Match-V5 比賽清單"] = "FAIL"
            self.results["Match-V5 比賽詳情"] = "FAIL"
            self.results["玩家參與者資料定位"] = "FAIL"
            self.errors["Match-V5 比賽清單"] = err
            return False, False, False

        self.results["Match-V5 比賽清單"] = "PASS"

        # 測試單場比賽詳情
        target_match_id = match_ids[0]
        print(f"\n正在抓取單場比賽詳情: {target_match_id} (平台: {selected_platform})...")

        try:
            detail = client.get_match_detail(target_match_id, platform=selected_platform)

            # 驗證包含 metadata 與 info
            if "metadata" not in detail or "info" not in detail:
                err = f"Match-V5 回應資料缺少 metadata 或 info 結構 (Keys: {list(detail.keys())})"
                print(f"❌ {err}")
                self.results["Match-V5 比賽詳情"] = "FAIL"
                self.results["玩家參與者資料定位"] = "FAIL"
                self.errors["Match-V5 比賽詳情"] = err
                return True, False, False

            print(f"✅ 成功取得比賽詳細資料，包含 metadata 與 info (遊戲模式: {detail['info'].get('gameMode')}, 時長: {detail['info'].get('gameDuration')}s)")
            self.results["Match-V5 比賽詳情"] = "PASS"

            # 驗證 info.participants 與定位玩家參與者資料
            participants = detail["info"].get("participants", [])
            if not isinstance(participants, list) or len(participants) == 0:
                err = "info.participants 不存在或為空清單。"
                print(f"❌ {err}")
                self.results["玩家參與者資料定位"] = "FAIL"
                self.errors["玩家參與者資料定位"] = err
                return True, True, False

            # 定位對應 PUUID 之玩家參與者
            target_participant = None
            for p in participants:
                if p.get("puuid") == self.puuid:
                    target_participant = p
                    break

            if not target_participant:
                err = f"未能在 info.participants ({len(participants)} 位玩家) 中定位到目標 PUUID ({mask_puuid(self.puuid)})。"
                print(f"❌ {err}")
                self.results["玩家參與者資料定位"] = "FAIL"
                self.errors["玩家參與者資料定位"] = err
                return True, True, False

            champ = target_participant.get("championName", "Unknown")
            win = target_participant.get("win", False)
            kills = target_participant.get("kills", 0)
            deaths = target_participant.get("deaths", 0)
            assists = target_participant.get("assists", 0)

            print(f"✅ 成功定位目標玩家參與者資料:")
            print(f"   - 使用英雄: {champ}")
            print(f"   - 比賽結果: {'勝利 (Win)' if win else '失敗 (Loss)'}")
            print(f"   - KDA: {kills}/{deaths}/{assists}")

            self.results["玩家參與者資料定位"] = "PASS"
            return True, True, True

        except Exception as e:
            err = f"獲取比賽詳情失敗: {type(e).__name__} - {str(e)}"
            print(f"❌ {err}")
            self.results["Match-V5 比賽詳情"] = "FAIL"
            self.results["玩家參與者資料定位"] = "FAIL"
            self.errors["Match-V5 比賽詳情"] = err
            return True, False, False

    def test_groq_api(self) -> Tuple[bool, bool]:
        """測試 7 & 8: 驗證 Groq API Key 載入與模型極簡呼叫"""
        print("\n--- [7/8 & 8/8] 測試 Groq API 連線 ---")
        if not settings.is_groq_api_configured:
            err = "Groq API Key 未設定或仍為範例佔位符號，請確認 .env 設定。"
            print(f"❌ {err}")
            self.results["Groq API Key 載入"] = "FAIL"
            self.results["Groq 模型呼叫"] = "FAIL"
            self.errors["Groq API Key 載入"] = err
            return False, False

        print(f"✅ Groq API Key 已正確載入 (安全遮蔽預覽: {settings.mask_key(settings.GROQ_API_KEY)})")
        print(f"使用的 Groq 模型: {settings.GROQ_MODEL}")
        self.results["Groq API Key 載入"] = "PASS"

        # 透過官方 REST API 發送最簡單的測試請求
        url = "https://api.groq.com/openai/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {settings.GROQ_API_KEY}",
            "Content-Type": "application/json",
            "User-Agent": f"LoL-AI-Analyst/{settings.APP_VERSION}",
        }
        payload = {
            "model": settings.GROQ_MODEL,
            "messages": [
                {"role": "user", "content": "請只回覆：Groq API connection successful。"}
            ],
            "max_tokens": 150,
            "temperature": 0.0,
        }

        try:
            print(f"發送 Groq API 握手請求至: {url}...")
            response = requests.post(url, headers=headers, json=payload, timeout=15)

            if response.status_code == 200:
                resp_json = response.json()
                returned_model = resp_json.get("model", settings.GROQ_MODEL)
                content = resp_json.get("choices", [{}])[0].get("message", {}).get("content", "").strip()

                print(f"✅ Groq API 回應成功 (HTTP 200 OK)")
                print(f"✅ 回應模型名稱: {returned_model}")
                print(f"✅ 模型回應內容: {content}")

                self.results["Groq 模型呼叫"] = "PASS"
                return True, True

            elif response.status_code in (401, 403):
                err = f"Groq API 認證失敗 ({response.status_code})：請確認 GROQ_API_KEY 是否有效。"
                print(f"❌ {err}")
                self.results["Groq 模型呼叫"] = "FAIL"
                self.errors["Groq 模型呼叫"] = err
                return True, False

            elif response.status_code == 404:
                err = f"Groq 模型不存在或端點錯誤 (404)：模型 '{settings.GROQ_MODEL}' 可能不存在、已退役或未開放使用。回應: {response.text}"
                print(f"❌ {err}")
                self.results["Groq 模型呼叫"] = "FAIL"
                self.errors["Groq 模型呼叫"] = err
                return True, False

            elif response.status_code == 429:
                err = f"Groq API 觸發速率限制 (429)：{response.text}"
                print(f"❌ {err}")
                self.results["Groq 模型呼叫"] = "FAIL"
                self.errors["Groq 模型呼叫"] = err
                return True, False

            else:
                err = f"Groq API 回傳非預期狀態碼 ({response.status_code})：{response.text}"
                print(f"❌ {err}")
                self.results["Groq 模型呼叫"] = "FAIL"
                self.errors["Groq 模型呼叫"] = err
                return True, False

        except requests.Timeout as e:
            err = f"Groq API 請求逾時 (超過 15 秒)：{str(e)}"
            print(f"❌ {err}")
            self.results["Groq 模型呼叫"] = "FAIL"
            self.errors["Groq 模型呼叫"] = err
            return True, False
        except Exception as e:
            err = f"Groq API 呼叫異常: {type(e).__name__} - {str(e)}"
            print(f"❌ {err}")
            self.results["Groq 模型呼叫"] = "FAIL"
            self.errors["Groq 模型呼叫"] = err
            return True, False

    def run_all(self):
        """執行所有測試並印出匯總表格"""
        print("=================================================================")
        print("          LoL AI Analyst - Phase 2 真實 API 整合測試              ")
        print("=================================================================")

        # 1. Riot API Key 載入
        riot_ok = self.test_riot_key_loading()

        # 2 & 3. Account-V1 測試
        if riot_ok:
            account_ok = self.test_account_v1()
            # 4, 5, 6. Match-V5 測試
            if account_ok:
                self.test_match_v5()
            else:
                self.results["Match-V5 比賽清單"] = "FAIL"
                self.results["Match-V5 比賽詳情"] = "FAIL"
                self.results["玩家參與者資料定位"] = "FAIL"
        else:
            self.results["Account-V1 真實連線"] = "FAIL"
            self.results["Riot ID → PUUID"] = "FAIL"
            self.results["Match-V5 比賽清單"] = "FAIL"
            self.results["Match-V5 比賽詳情"] = "FAIL"
            self.results["玩家參與者資料定位"] = "FAIL"

        # 7 & 8. Groq API 測試
        self.test_groq_api()

        print("\n=================================================================")
        print("                       測試結果匯總表                              ")
        print("=================================================================")
        print(f"| {'測試項目':<22} | {'結果':<10} |")
        print(f"|{'-'*24}|{'-'*12}|")

        ordered_items = [
            "Riot API Key 載入",
            "Account-V1 真實連線",
            "Riot ID → PUUID",
            "Match-V5 比賽清單",
            "Match-V5 比賽詳情",
            "玩家參與者資料定位",
            "Groq API Key 載入",
            "Groq 模型呼叫",
        ]

        for item in ordered_items:
            status = self.results.get(item, "NOT RUN")
            print(f"| {item:<22} | {status:<10} |")

        print("=================================================================")

        if self.errors:
            print("\n⚠️ 錯誤詳情備忘：")
            for k, v in self.errors.items():
                print(f" - [{k}]: {v}")


if __name__ == "__main__":
    tester = RealApiIntegrationTester()
    tester.run_all()
