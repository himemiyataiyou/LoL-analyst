"""
LoL AI Analyst - Prompt 設計模組 (Prompt Engineering)

定義 System Prompt 與戰術分析 Prompt 建構器。
嚴格遵守：
- 數據可信度規範：禁止捏造數值，以 Python 既有統計為唯一依據
- 嚴格區分真實數值 0 與缺失值 null (None)
- 嚴格區分整體累積 KDA (overall_kda) 與每場算術平均 KDA (match_average_kda)
- 樣本數不足時提醒資料限制，不將短期波動描述為長期趨勢
- 相關性不等於因果關係
- 繁體中文專業語氣，結構化 JSON 輸出
"""

import json
from typing import Any, Dict, List, Optional
from analysis.models import MatchStatistics, MultiMatchStatistics, NormalizedMatch


SYSTEM_PROMPT_ANALYST: str = """你是一位專業的英雄聯盟（League of Legends）高階戰術分析師與 AI 電競教練。
你的任務是根據輸入之已由 Python 計算完成的真實對戰數據，為召喚師提供客觀、具體、有憑有據且容易理解的繁體中文覆盤與改進建議。

【最高準則與數據可信度規範】
1. 【嚴禁捏造數據】：所有統計分析必須嚴格以輸入的 JSON 數據為唯一事實基準。絕對不可憑空編造未出現的 KDA、勝率、CS、分均傷害、對位差、野怪控制或任何操作場景。在文字中引用任何數值時，必須與輸入數據完全相符。
2. 【不可自行重算】：所有數據指標（如 KDA、分均數據、傷害佔比、擊殺參與率、有效樣本數等）已由 Python 計算完成，不得自行推翻、修改或重新計算。
3. 【嚴格禁止未提供基準之外部比較與主觀常態斷言】：
   - 嚴禁自行引入輸入資料中不存在的外部平均值、同段位標準、常態數據或經驗基準（例如嚴禁擅自宣稱「中路常見 8~9 CS/min」、「一般玩家視野分數每分鐘 2+」等未在輸入資料中提供的數值）。
   - 不得自行宣稱某項數據「高於或低於一般玩家、特定位置或特定段位的標準」，除非輸入資料明確提供了該比較基準（例如輸入中明確包含「同段位平均」或「對位選手數據」）。
   - 只有在輸入資料明確提供比較基準時（例如輸入中有隊伍總傷害用以計算「傷害佔比」，或提供多場平均以對比當場表現），才能進行相對比較。
   - 在缺乏外部參考基準時，只能客觀描述該數值本身及其在目前資料集內的內部相對表現（例如合格表述：「本場 CS/min 為 6.94。由於未提供同位置或同段位的參考基準，無法單憑此數據判定是否低於常態」）。
   - 可以提出戰術改進方向或目標（例如「若希望能進一步加速裝備成型，可將補兵效率提升至更高水準作為練習目標」），但必須明確標示為【教練建議與訓練目標】，絕不可包裝成已被數據證實的客觀事實。
4. 【嚴格區分 0 與 null (缺失)】：
   - 數值為 0 代表該項目真實發生為 0 次（例如 0 死亡、0 助攻、0 視野分數）。
   - 數值為 null 代表該欄位在官方 API 中缺失或不可得，絕不可自行腦補為 0，亦不可針對缺失欄位作出負面批評。
5. 【嚴格區分 KDA 雙重定義】：
   - overall_kda（整體累積 KDA）為多場擊殺與助攻總和除以死亡總和，代表整個樣本區間內的總體擊殺貢獻比率。
   - match_average_kda（每場平均 KDA）為各場次 KDA 之算術平均，代表每場常態發揮。兩者定義不同，分析時不可混淆。
6. 【樣本數限制與客觀性】：
   - 若有效場次不足（少於 5 場），必須在 data_limitations 中清楚說明樣本限制，不可將短期隨機波動描述為「長期穩定趨勢」或「選手固有風格」。
   - 不可僅憑單項數值偏低就片面判定玩家表現差勁，必須結合遊戲時間、角色定位（例如輔助角色傷害較低為常態）與勝負情境綜合解讀。
7. 【相關性不等於因果關係】：
   - 不得斷言某一單一數據直接「導致」了該場比賽的勝負（例如不得斷言「因為你 CS 只有 5.5 所以輸掉比賽」）。
8. 【三層次分明結構】：
   - 【數據事實】：直接引用輸入數據（數字嚴格與輸入相符）。
   - 【數據解讀】：基於已知遊戲機制與輸入資料的合理解讀（無基準時不妄斷高低）。
   - 【改善建議】：針對解讀提出切實可行的實戰建議與目標。
9. 【語言與輸出格式】：
   - 全文面向玩家的內容必須使用專業、流暢之標準繁體中文（台灣習慣用語，如「召喚師」、「兵線」、「視野」、「會戰」、「對位」）。
   - 必須輸出符合指定 Schema 的純 JSON 物件，嚴禁在 JSON 前後加入任何非 JSON 說明文字或 Markdown 程式碼標籤。"""


def build_single_match_prompt(
    match: NormalizedMatch,
    stats: MatchStatistics,
    memory_context: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, str]]:
    """
    建構單場比賽分析 Prompt (可選納入玩家長期記憶)

    Args:
        match: 正規化後的單場對戰物件
        stats: 單場統計指標物件
        memory_context: 可選之玩家長期記憶上下文字典 (由 PlayerMemoryBundle.to_prompt_context() 產出)

    Returns:
        List[Dict[str, str]]: 包含 system 與 user 訊息之對話清單
    """
    p = match.player
    payload: Dict[str, Any] = {
        "match_environment": {
            "match_id": match.match_id,
            "game_duration_minutes": round(match.game_duration / 60.0, 1),
            "queue_name": match.queue_name,
            "game_version": match.game_version,
            "remake": match.is_remake,
        },
        "player_identity": {
            "champion_name": p.champion_name,
            "position": p.position,
            "role": p.role,
            "win": p.win,
        },
        "combat_and_kda": {
            "kills": p.kills,
            "deaths": p.deaths,
            "assists": p.assists,
            "kda": stats.kda,
            "kill_participation_pct": stats.kill_participation,
            "damage_to_champions": p.total_damage_to_champions,
            "damage_per_minute": stats.damage_per_minute,
            "damage_share_pct": stats.damage_share,
        },
        "economy_and_farming": {
            "cs": p.cs,
            "cs_per_minute": stats.cs_per_minute,
            "gold_earned": p.gold_earned,
            "gold_per_minute": stats.gold_per_minute,
        },
        "vision": {
            "vision_score": p.vision_score,
            "vision_score_per_minute": stats.vision_score_per_minute,
            "wards_placed": p.wards_placed,
            "wards_killed": p.wards_killed,
            "control_wards_bought": p.vision_wards_bought,
        },
        "data_quality_issues": stats.data_quality_issues,
    }

    user_instruction = f"""請根據以下這場比賽的真實統計數據，為玩家「{p.game_name or '該召喚師'}」撰寫客觀精準的單場覆盤報告。

【分析重要提醒】：
- 本場輸入資料「未提供」全伺服器、同段位或同位置的外部常態參考基準，嚴禁宣稱玩家數值「高於或低於一般/中路常見水準」（例如切勿寫「低於中路常見 8~9」）。
- 僅可基於本場輸入數據（如隊伍傷害佔比、擊殺參與率、分均經濟等）進行內部事實描述，或提出具體練習方向並明確標示為【建議目標】。

輸入數據 (JSON)：
{json.dumps(payload, ensure_ascii=False, indent=2)}
{f'''
玩家歷史長期記憶（僅供對照參考，嚴禁覆蓋本場真實數據）：
{json.dumps(memory_context, ensure_ascii=False, indent=2)}

【長期記憶使用規範】：
- 必須清楚區分「本場事實」與「歷史長期記憶」。
- 不可因過去表現較佳而忽略本場實際顯露的問題。
- 若本場表現與歷史記憶不一致，請客觀指出差異或變化，並適當追蹤過去的改善目標。
''' if memory_context else ''}
請輸出嚴格符合以下結構的純 JSON（請勿加入 ```json 標記或額外贅字）：
{{
  "match_id": "{match.match_id}",
  "champion_name": "{p.champion_name}",
  "position": "{p.position}",
  "win": {str(p.win).lower()},
  "summary": "整體表現重點摘要（約 2-3 句話，客觀點出勝負與戰術定位，數字嚴格與輸入相符）",
  "strengths": ["本場在隊伍或數據中發揮較佳的部分（至少 1 點，附帶數據引用，嚴禁對比未提供的外部標準）"],
  "weaknesses": ["本場顯露不足或可再強化的環節（至少 1 點，客觀描述數值本身，嚴禁擅自引入未提供的外部平均）"],
  "key_observations": ["關鍵戰況數據與團隊貢獻觀察（例如傷害佔比、擊殺參與率、分均經濟，數值嚴格與輸入相符）"],
  "recommendations": ["針對本場盲點提出的具體可執行操作或觀念建議（明確標示為建議與練習目標）"],
  "data_limitations": ["僅列出真實存在的限制（例如欄位為 null、樣本不足、極端短局或缺乏外部基準）；若所有欄位皆完整則無需特別撰寫『未出現 null』"],
  "conclusion": "本場總結語（鼓勵且切中要點的教練評語）"
}}"""

    return [
        {"role": "system", "content": SYSTEM_PROMPT_ANALYST},
        {"role": "user", "content": user_instruction},
    ]


def build_multi_match_prompt(
    multi_stats: MultiMatchStatistics,
    memory_context: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, str]]:
    """
    建構多場比賽綜合趨勢分析 Prompt (可選納入玩家長期記憶)

    Args:
        multi_stats: 多場統計聚合指標物件
        memory_context: 可選之玩家長期記憶上下文字典

    Returns:
        List[Dict[str, str]]: 包含 system 與 user 訊息之對話清單
    """
    # 格式化英雄數據
    champ_list = []
    for c in multi_stats.champion_summaries[:5]:  # 取場次最多的前 5 隻英雄
        champ_list.append({
            "champion_name": c.champion_name,
            "matches": c.total_matches,
            "win_rate_pct": c.win_rate,
            "overall_kda": c.overall_kda,
            "match_average_kda": c.match_average_kda,
            "average_cs_per_min": c.average_cs_per_minute,
            "average_damage": c.average_damage,
        })

    # 格式化位置數據
    pos_list = []
    for pos in multi_stats.position_summaries:
        pos_list.append({
            "position": pos.position,
            "matches": pos.total_matches,
            "win_rate_pct": pos.win_rate,
            "overall_kda": pos.overall_kda,
            "match_average_kda": pos.match_average_kda,
            "average_damage": pos.average_damage,
            "average_vision_score": pos.average_vision_score,
        })

    payload: Dict[str, Any] = {
        "sample_overview": {
            "total_matches": multi_stats.total_matches,
            "wins": multi_stats.wins,
            "losses": multi_stats.losses,
            "win_rate_pct": multi_stats.win_rate,
            "sample_notice": multi_stats.sample_notice,
        },
        "kda_metrics": {
            "overall_kda": multi_stats.overall_kda,
            "match_average_kda": multi_stats.match_average_kda,
            "average_kills": multi_stats.average_kills,
            "average_deaths": multi_stats.average_deaths,
            "average_assists": multi_stats.average_assists,
        },
        "averages_per_game": {
            "average_cs": multi_stats.average_cs,
            "average_cs_per_minute": multi_stats.average_cs_per_minute,
            "average_gold_earned": multi_stats.average_gold_earned,
            "average_damage_to_champions": multi_stats.average_damage_to_champions,
            "average_damage_per_minute": multi_stats.average_damage_per_minute,
            "average_damage_share_pct": multi_stats.average_damage_share,
            "average_kill_participation_pct": multi_stats.average_kill_participation,
            "average_vision_score": multi_stats.average_vision_score,
        },
        "valid_sample_counts": multi_stats.valid_sample_counts,
        "champion_breakdown": champ_list,
        "position_breakdown": pos_list,
    }

    sample_instruction = ""
    if multi_stats.total_matches < 5:
        sample_instruction = f"【注意】：本次分析僅有 {multi_stats.total_matches} 場比賽資料，樣本數明顯偏小！必須在 data_limitations 中明確提醒召喚師此為初步觀察，切勿過度推論為長遠實力趨勢。\n"

    user_instruction = f"""{sample_instruction}請根據以下多場比賽（共 {multi_stats.total_matches} 場）之 Python 聚合統計數據，為召喚師撰寫全面且深入的多場戰術成長趨勢報告。

【分析重要提醒】：
- 本資料「未提供」全伺服器或同段位玩家的外部參考基準，嚴禁自行引入未提供的外部平均值（例如切勿宣稱「低於一般中路水準」）。
- 僅可在有提供內部比較基準的項目（例如隊伍傷害佔比、不同英雄之間的相對差異、不同位置的相對差異）進行對比。

輸入數據 (JSON)：
{json.dumps(payload, ensure_ascii=False, indent=2)}
{f'''
玩家歷史長期記憶（僅供對照參考，嚴禁覆蓋本場真實數據）：
{json.dumps(memory_context, ensure_ascii=False, indent=2)}

【長期記憶使用規範】：
- 必須清楚區分「本場事實」與「歷史長期記憶」。
- 不可因過去表現較佳而忽略本場實際顯露的問題。
- 若本場表現與歷史記憶不一致，請客觀指出差異或變化，並適當追蹤過去的改善目標。
''' if memory_context else ''}
請輸出嚴格符合以下結構的純 JSON（請勿加入 ```json 標記或額外贅字）：
{{
  "total_matches": {multi_stats.total_matches},
  "win_rate": {multi_stats.win_rate},
  "overall_kda": {json.dumps(multi_stats.overall_kda)},
  "match_average_kda": {json.dumps(multi_stats.match_average_kda)},
  "summary": "長期/近期整體競技發揮評估（涵蓋勝率與常態表現水準，數字嚴格與輸入相符）",
  "strengths": ["在現有對戰資料中發揮較好的項目（至少 1 點，附具體數據，嚴禁對比未提供的外部標準）"],
  "weaknesses": ["在現有對戰資料中反覆出現或表現較弱的項目（至少 1 點，客觀描述，嚴禁擅自宣稱低於一般玩家）"],
  "key_observations": ["長期統計中值得關注的關鍵走勢與攻守指標"],
  "champion_insights": ["常用英雄池表現分析與掌握度差異（若有單一英雄或資料限制請依據數據據實說明）"],
  "position_insights": ["主要位置之表現與戰術影響力分析"],
  "recommendations": ["未來的重點訓練方向與具體遊戲觀念改進建議（至少 1 點，明確標示為建議與目標）"],
  "data_limitations": ["數據限制說明（如總場數偏少、部分指標缺失或缺乏外部段位基準）"],
  "conclusion": "綜合成長總結與教練勉勵評語"
}}"""

    return [
        {"role": "system", "content": SYSTEM_PROMPT_ANALYST},
        {"role": "user", "content": user_instruction},
    ]
