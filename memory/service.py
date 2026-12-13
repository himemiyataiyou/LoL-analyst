"""
LoL AI Analyst - 玩家長期記憶核心服務 (Player Memory Service)

嚴格劃分 Python 與 LLM 職責：
- Python 負責：讀取使用者自己的歷史比賽、去重檢核、呼叫 Phase 3 MatchCalculator
  計算所有長期統計數據（保留 None 絕不補 0）、控制可信度分級 (insufficient_data / tentative / confirmed)
  與鎖定實際出現過的英雄與位置。
- Groq LLM 負責：根據 Python 算出的客觀數據與舊記憶摘要，歸納文字摘要、優勢、待改善點與改善目標。
"""

import json
import uuid
from typing import Any, Dict, List, Optional

from analysis.calculator import MatchCalculator
from analysis.models import MultiMatchStatistics, NormalizedMatch
from database.connection import DatabaseManager
from database.repositories import MatchRepository
from llm.analyzer import _extract_json_from_text
from llm.exceptions import LLMOutputValidationError
from llm.groq_client import GroqClient
from utils.logger import get_logger
from memory.exceptions import MemoryUpdateError
from memory.models import (
    ImprovementGoal,
    PerformanceMemory,
    PlayerMemoryBundle,
    PlayerMemoryProfile,
)
from memory.repository import MemoryRepository

logger = get_logger(__name__)


SYSTEM_PROMPT_MEMORY_SYNTHESIS: str = """你是一位專業的英雄聯盟（League of Legends）AI 長期教練記憶整理師。
你的任務是根據 Python 計算完成的最新長期統計數據，以及玩家先前的記憶摘要（若有），歸納出客觀、精簡且可信度高的繁體中文玩家長期記憶檔案。

【記憶歸納最高可信度原則】
1. 【嚴禁編造與擅改數值】：所有勝率、KDA、CS/min、分均傷害、場次數皆以輸入 JSON 為唯一事實。不得自行重新計算或修改任何數字。
2. 【嚴格區分 0 與 null】：數值為 null 代表該欄位缺失或無有效樣本，絕不可當成 0 處理或批評。
3. 【嚴格禁止未提供基準之外部比較】：不得引入輸入資料中不存在的全服、同段位或同位置常態標準（例如嚴禁寫「低於中路常見 8~9」）。
4. 【不得虛構英雄與位置】：只能提及輸入資料中實際出現的英雄與位置。
5. 【可信度與樣本限制】：
   - Python 已標記本次記憶的可信度狀態 (`confidence_level`)：
     * `insufficient_data` (< 3 場)：必須誠實註明樣本過少，不可宣稱玩家具有任何固定習慣或長期風格。
     * `tentative` (3~7 場)：僅能描述為「初步觀察跡象」，不可下絕對定論。
     * `confirmed` (>= 8 場)：可根據充分樣本歸納較穩定的傾向，但仍須保留變化空間。
6. 【新舊記憶對比原則】：若輸入包含 `previous_profile_summary`，應對比最新統計與舊記憶是否一致；若有變化應客觀指出趨勢轉變，不可盲目保留過時結論。
7. 【相關性不等於因果關係】：不可斷言單項指標直接導致勝敗。
8. 【輸出格式】：必須輸出純 JSON 物件，使用標準繁體中文。"""


def determine_confidence_level(total_matches: int) -> str:
    """由 Python 嚴格根據樣本數控制記憶可信度狀態，不交由 LLM 決定"""
    if total_matches < 3:
        return "insufficient_data"
    if total_matches < 8:
        return "tentative"
    return "confirmed"


class PlayerMemoryService:
    """玩家長期 AI 記憶建立、更新與管理服務"""

    def __init__(
        self,
        db: DatabaseManager,
        llm_client: Optional[GroqClient] = None,
    ):
        self.db = db
        self.match_repo = MatchRepository(db)
        self.memory_repo = MemoryRepository(db)
        self.llm_client = llm_client or GroqClient()

    def get_memory(
        self,
        user_id: str,
        account_id: Optional[str] = None,
    ) -> Optional[PlayerMemoryBundle]:
        """取得使用者的長期記憶（若尚未建立回傳 None）"""
        return self.memory_repo.get_memory_bundle_optional(user_id=user_id, account_id=account_id)

    def delete_memory(
        self,
        user_id: str,
        account_id: Optional[str] = None,
        acting_user_id: Optional[str] = None,
    ) -> int:
        """刪除使用者的長期記憶（不影響其對戰與分析歷史）"""
        return self.memory_repo.delete_user_memory(
            user_id=user_id,
            account_id=account_id,
            acting_user_id=acting_user_id,
        )

    def build_or_update_memory(
        self,
        user_id: str,
        account_id: Optional[str] = None,
        queue_filter: Optional[int] = None,
        update_reason: str = "手動觸發記憶更新",
        force_refresh: bool = False,
        match_limit: int = 100,
    ) -> PlayerMemoryBundle:
        """
        根據使用者自己的歷史比賽資料建立或更新長期記憶。
        - 自動過濾重複比賽 (processed_match_ids)
        - 若無新增比賽且未指定 force_refresh，直接回傳既有記憶避免多餘 LLM 呼叫
        """
        # 1. 讀取該使用者名下的歷史對戰（嚴格隔離 user_id）
        records = self.match_repo.list_user_matches(
            user_id=user_id,
            account_id=account_id,
            queue_id=queue_filter,
            limit=match_limit,
        )

        # 依 match_id 嚴格去重，確保同一場比賽不會重複計入
        unique_records_map = {}
        for rec in records:
            if rec.match_id not in unique_records_map:
                unique_records_map[rec.match_id] = rec
        deduped_records = list(unique_records_map.values())
        all_match_ids = [r.match_id for r in deduped_records]

        # 檢查既有記憶與已處理清單
        existing_bundle = self.memory_repo.get_memory_bundle_optional(user_id=user_id, account_id=account_id)
        existing_processed = set(existing_bundle.profile.processed_match_ids) if existing_bundle else set()
        new_match_ids = [mid for mid in all_match_ids if mid not in existing_processed]

        if existing_bundle and not new_match_ids and not force_refresh:
            logger.info("無新增比賽且未強制刷新，直接回傳既有記憶: user_id=%s", user_id)
            return existing_bundle

        # 2. 還原為 Phase 3 NormalizedMatch 並由 Python 計算長期統計
        normalized_matches: List[NormalizedMatch] = [
            self.match_repo.to_normalized_match(r) for r in deduped_records
        ]

        if len(normalized_matches) == 0:
            # 0 場比賽：直接由 Python 建立 insufficient_data 記憶，不呼叫 LLM
            return self._save_empty_memory(
                user_id=user_id,
                account_id=account_id,
                existing_bundle=existing_bundle,
                update_reason=update_reason,
            )

        multi_stats: MultiMatchStatistics = MatchCalculator.calculate_multi_match(
            normalized_matches,
            queue_filter=queue_filter,
        )
        confidence_level = determine_confidence_level(multi_stats.total_matches)

        # 由 Python 嚴格鎖定實際出現的英雄與位置（LLM 不可創造）
        actual_positions = [p.position for p in multi_stats.position_summaries]
        actual_champions = [c.champion_name for c in multi_stats.champion_summaries[:5]]

        # 3. 建構 PerformanceMemory (嚴格保留 None，不補 0)
        champ_stats_dicts = [c.to_dict() for c in multi_stats.champion_summaries]
        pos_stats_dicts = [p.to_dict() for p in multi_stats.position_summaries]
        obs_period = f"最近 {multi_stats.total_matches} 場對戰"

        perf_memory = PerformanceMemory(
            perf_id=existing_bundle.performance.perf_id if (existing_bundle and existing_bundle.performance) else f"prf_{uuid.uuid4().hex[:12]}",
            memory_id=existing_bundle.profile.memory_id if existing_bundle else "",
            user_id=user_id,
            total_matches=multi_stats.total_matches,
            win_rate=multi_stats.win_rate,
            overall_kda=multi_stats.overall_kda,
            match_average_kda=multi_stats.match_average_kda,
            average_cs_per_min=multi_stats.average_cs_per_minute,
            average_damage_per_min=multi_stats.average_damage_per_minute,
            average_vision_score=multi_stats.average_vision_score,
            champion_statistics=champ_stats_dicts,
            position_statistics=pos_stats_dicts,
            valid_sample_counts=multi_stats.valid_sample_counts,
            observation_period=obs_period,
        )

        # 4. 呼叫 Groq LLM 進行文字歸納 (將 Python 統計結果與舊摘要交給 LLM)
        previous_summary = existing_bundle.profile.profile_summary if existing_bundle else None
        llm_synthesis = self._synthesize_with_llm(
            multi_stats=multi_stats,
            confidence_level=confidence_level,
            previous_summary=previous_summary,
        )

        profile = PlayerMemoryProfile(
            memory_id=existing_bundle.profile.memory_id if existing_bundle else f"mem_{uuid.uuid4().hex[:12]}",
            user_id=user_id,
            account_id=account_id,
            confidence_level=confidence_level,
            profile_summary=llm_synthesis["profile_summary"],
            primary_positions=actual_positions,
            frequently_played_champions=actual_champions,
            strengths=llm_synthesis["strengths"],
            weaknesses=llm_synthesis["weaknesses"],
            processed_match_ids=all_match_ids,
        )

        # 5. 保存至資料庫並記錄 MemoryUpdateHistory
        saved_bundle = self.memory_repo.save_memory_state(
            user_id=user_id,
            profile=profile,
            performance=perf_memory,
            update_reason=update_reason,
            used_match_ids=all_match_ids,
            previous_summary=previous_summary,
            model_name=self.llm_client.model,
        )

        # 6. 若 LLM 歸納出新的改善目標，為尚未存在類似目標的項目建立 active 目標
        existing_goal_texts = {g.goal_description for g in saved_bundle.goals if g.status in ("active", "improving")}
        for g_item in llm_synthesis.get("suggested_goals", []):
            g_desc = str(g_item.get("goal_description", "")).strip()
            g_metric = str(g_item.get("related_metric", "")).strip()
            if g_desc and g_desc not in existing_goal_texts:
                self.memory_repo.create_goal(
                    user_id=user_id,
                    goal_description=g_desc,
                    related_metric=g_metric,
                    account_id=account_id,
                    evidence_match_count=multi_stats.total_matches,
                )
                existing_goal_texts.add(g_desc)

        return self.memory_repo.get_memory_bundle(user_id=user_id, account_id=account_id)

    def _save_empty_memory(
        self,
        user_id: str,
        account_id: Optional[str],
        existing_bundle: Optional[PlayerMemoryBundle],
        update_reason: str,
    ) -> PlayerMemoryBundle:
        """0 場比賽時直接建立資料不足記憶，不浪費 LLM 請求"""
        previous_summary = existing_bundle.profile.profile_summary if existing_bundle else None
        profile = PlayerMemoryProfile(
            memory_id=existing_bundle.profile.memory_id if existing_bundle else f"mem_{uuid.uuid4().hex[:12]}",
            user_id=user_id,
            account_id=account_id,
            confidence_level="insufficient_data",
            profile_summary="目前尚無歷史對戰紀錄，資料不足以建立玩家表現記憶。",
            primary_positions=[],
            frequently_played_champions=[],
            strengths=[],
            weaknesses=[],
            processed_match_ids=[],
        )
        perf = PerformanceMemory(
            perf_id=existing_bundle.performance.perf_id if (existing_bundle and existing_bundle.performance) else f"prf_{uuid.uuid4().hex[:12]}",
            memory_id=profile.memory_id,
            user_id=user_id,
            total_matches=0,
            observation_period="0 場對戰",
        )
        return self.memory_repo.save_memory_state(
            user_id=user_id,
            profile=profile,
            performance=perf,
            update_reason=update_reason,
            used_match_ids=[],
            previous_summary=previous_summary,
            model_name=None,
        )

    def _synthesize_with_llm(
        self,
        multi_stats: MultiMatchStatistics,
        confidence_level: str,
        previous_summary: Optional[str],
    ) -> Dict[str, Any]:
        """呼叫 GroqClient 歸納記憶文字並嚴格驗證 JSON 格式"""
        payload = {
            "confidence_level": confidence_level,
            "previous_profile_summary": previous_summary,
            "current_python_statistics": {
                "total_matches": multi_stats.total_matches,
                "win_rate_pct": multi_stats.win_rate,
                "overall_kda": multi_stats.overall_kda,
                "match_average_kda": multi_stats.match_average_kda,
                "average_cs_per_minute": multi_stats.average_cs_per_minute,
                "average_damage_per_minute": multi_stats.average_damage_per_minute,
                "average_vision_score": multi_stats.average_vision_score,
                "valid_sample_counts": multi_stats.valid_sample_counts,
                "champions": [c.to_dict() for c in multi_stats.champion_summaries[:5]],
                "positions": [p.to_dict() for p in multi_stats.position_summaries],
            },
        }

        user_prompt = f"""請根據以下 Python 計算之真實統計數據與先前記憶摘要，整理玩家的最新長期記憶 JSON。

輸入資料 (JSON)：
{json.dumps(payload, ensure_ascii=False, indent=2)}

請輸出嚴格符合以下結構的純 JSON（不要包含 Markdown 標籤）：
{{
  "profile_summary": "整合新舊數據後的玩家整體表現摘要（約 2-3 句繁體中文；若 confidence_level 為 insufficient_data，必須明確註明樣本過少）",
  "strengths": ["從數據觀察到的優勢項目（若資料不足可簡要說明或給空陣列）"],
  "weaknesses": ["從數據觀察到的待改善項目（嚴禁引用未提供之外部基準）"],
  "suggested_goals": [
    {{
      "goal_description": "具體可追蹤的改善目標描述",
      "related_metric": "相關指標名稱（例如 cs_per_minute 或 vision_score）"
    }}
  ]
}}"""

        messages = [
            {"role": "system", "content": SYSTEM_PROMPT_MEMORY_SYNTHESIS},
            {"role": "user", "content": user_prompt},
        ]

        raw_text = self.llm_client.chat_completion(messages=messages, temperature=0.2, json_mode=True)
        parsed = _extract_json_from_text(raw_text)

        summary = str(parsed.get("profile_summary") or "").strip()
        if not summary:
            raise MemoryUpdateError("LLM 歸納記憶失敗：回傳之 profile_summary 為空。")

        strengths = parsed.get("strengths")
        weaknesses = parsed.get("weaknesses")
        if not isinstance(strengths, list) or not isinstance(weaknesses, list):
            raise MemoryUpdateError("LLM 歸納記憶格式錯誤：strengths 與 weaknesses 必須為陣列。")

        suggested_goals = parsed.get("suggested_goals") or []
        if not isinstance(suggested_goals, list):
            suggested_goals = []

        return {
            "profile_summary": summary,
            "strengths": [str(s).strip() for s in strengths if str(s).strip()],
            "weaknesses": [str(w).strip() for w in weaknesses if str(w).strip()],
            "suggested_goals": [g for g in suggested_goals if isinstance(g, dict)],
        }
