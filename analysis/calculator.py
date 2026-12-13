"""
LoL AI Analyst - 統計指標計算模組 (Statistical Calculator)

負責單場對戰關鍵指標計算與多場對戰聚合統計。
遵循原則：
- 區分真實數值 0 與缺失值 None，計算平均值時一律排除 None
- 當所有數值皆缺失時，安全回傳 None (序列化為 null)，絕不產生除以零或回傳偽造之 0
- 若必要欄位 (kills, deaths, assists) 缺失，不強行以 0 代替計算 KDA，KDA 回傳 None
- 若 deaths 確實為 0，正常使用原本的防除以零公式 (kills + assists) / max(deaths, 1)
- 明確區分「每場 KDA 算術平均 (match_average_kda)」與「整體總計 KDA (overall_kda)」
- 傷害佔比嚴格使用：玩家對英雄造成的傷害 / 該隊伍所有玩家對英雄造成的總傷害 * 100%
- 分母為 0 或缺失時，傷害佔比與擊殺參與率安全回傳 None
- 在多場統計中提供 valid_sample_counts 有效樣本數字典，供後續分析辨識資料完整度
"""

from collections import defaultdict
from typing import Dict, List, Optional, Union
from analysis.filters import QUEUE_RANKED_SOLO_DUO, get_queue_name
from analysis.models import (
    ChampionSummary,
    MatchStatistics,
    MultiMatchStatistics,
    NormalizedMatch,
    PositionSummary,
)


class MatchCalculator:
    """對戰統計計算器"""

    @staticmethod
    def _safe_average(
        values: List[Optional[Union[int, float]]],
        round_digits: int = 1,
    ) -> Optional[float]:
        """
        計算非 None 數值之平均值：
        - 排除清單中的所有 None 數值
        - 真實數值 0 正常視為有效數據參與計算
        - 若排除 None 後無任何有效數值，安全回傳 None (不拋出 ZeroDivisionError，亦不回傳偽造的 0)
        """
        valid_values = [v for v in values if v is not None]
        if not valid_values:
            return None
        return round(float(sum(valid_values)) / len(valid_values), round_digits)

    @staticmethod
    def calculate_kda(
        kills: Optional[int],
        deaths: Optional[int],
        assists: Optional[int],
    ) -> Optional[float]:
        """
        計算 KDA 比率：
        - 若 kills, deaths, assists 中任一欄位缺失 (None)，不可當作 0 計算，安全回傳 None
        - 若 deaths 為真實的 0，正常使用防除以零公式：(kills + assists) / max(deaths, 1) = kills + assists
        - 公式：(kills + assists) / max(deaths, 1)
        """
        if kills is None or deaths is None or assists is None:
            return None

        divisor = max(deaths, 1)
        return round(float(kills + assists) / divisor, 2)

    @classmethod
    def calculate_single_match(cls, match: NormalizedMatch) -> MatchStatistics:
        """
        計算單場對戰之特徵指標

        Args:
            match: 正規化後的單場對戰物件

        Returns:
            MatchStatistics: 單場特徵統計資料
        """
        p = match.player
        duration_minutes = max(round(match.game_duration / 60.0, 2), 0.1)

        # 計算 KDA (若戰績欄位缺失則為 None)
        kda = cls.calculate_kda(p.kills, p.deaths, p.assists)

        # 分均數據 (若數值缺失保留 None，若為 0 則計算為 0.0)
        cs_pm: Optional[float] = None
        if p.cs is not None:
            cs_pm = round(p.cs / duration_minutes, 2)

        gold_pm: Optional[float] = None
        if p.gold_earned is not None:
            gold_pm = round(p.gold_earned / duration_minutes, 2)

        damage_pm: Optional[float] = None
        if p.total_damage_to_champions is not None:
            damage_pm = round(p.total_damage_to_champions / duration_minutes, 2)

        vision_pm: Optional[float] = None
        if p.vision_score is not None:
            vision_pm = round(p.vision_score / duration_minutes, 2)

        # 傷害佔比 (Damage Share) 計算：
        # 公式：玩家對英雄造成的傷害 / 該玩家隊伍所有玩家對英雄造成的傷害 × 100%
        # 分子與分母嚴格使用相同欄位 (totalDamageDealtToChampions)
        damage_share: Optional[float] = None
        if (
            p.total_damage_to_champions is not None
            and match.team_total_damage_to_champions is not None
            and match.team_total_damage_to_champions > 0
        ):
            damage_share = round(
                (p.total_damage_to_champions / match.team_total_damage_to_champions) * 100.0,
                1,
            )

        # 擊殺參與率 (Kill Participation) 計算：
        # 公式：(玩家擊殺 + 助攻) / 隊伍總擊殺 × 100%
        kill_participation: Optional[float] = None
        if (
            p.kills is not None
            and p.assists is not None
            and match.team_total_kills is not None
            and match.team_total_kills > 0
        ):
            kill_participation = round(
                ((p.kills + p.assists) / match.team_total_kills) * 100.0,
                1,
            )

        data_issues = list(p.data_quality_issues)
        if kda is None:
            data_issues.append("KDA 無法計算 (戰績欄位不完整)")

        return MatchStatistics(
            match_id=match.match_id,
            queue_name=match.queue_name,
            game_duration_minutes=duration_minutes,
            win=p.win,
            champion_name=p.champion_name,
            position=p.position,
            kills=p.kills,
            deaths=p.deaths,
            assists=p.assists,
            kda=kda,
            cs=p.cs,
            cs_per_minute=cs_pm,
            gold_earned=p.gold_earned,
            gold_per_minute=gold_pm,
            total_damage_to_champions=p.total_damage_to_champions,
            damage_per_minute=damage_pm,
            damage_share=damage_share,
            kill_participation=kill_participation,
            vision_score=p.vision_score,
            wards_placed=p.wards_placed,
            wards_killed=p.wards_killed,
            vision_score_per_minute=vision_pm,
            data_quality_issues=data_issues,
        )

    @classmethod
    def calculate_multi_match(
        cls,
        matches: List[NormalizedMatch],
        queue_filter: Optional[int] = QUEUE_RANKED_SOLO_DUO,
    ) -> MultiMatchStatistics:
        """
        計算多場對戰之聚合統計數據（預設過濾為 Ranked Solo/Duo）

        KDA 計算定義：
        - overall_kda: 整體總計 KDA，計算公式為 (所有有效場次 K + A 總和) / max(所有有效場次 D 總和, 1)
        - match_average_kda: 每場 KDA 算術平均，計算公式為 sum(各場次 KDA) / 有效場次數
        平均值計算排除 None，全數缺失時回傳 None。
        提供 valid_sample_counts 統計各項指標之有效樣本數。
        """
        filtered: List[NormalizedMatch] = []
        for m in matches:
            if queue_filter is None or m.queue_id == queue_filter:
                filtered.append(m)

        total = len(filtered)
        queue_label = get_queue_name(queue_filter) if queue_filter is not None else "全模式對戰"

        # 空資料處理：安全返回預設統計，避免 ZeroDivisionError
        if total == 0:
            return MultiMatchStatistics(
                total_matches=0,
                wins=0,
                losses=0,
                win_rate=0.0,
                average_kills=None,
                average_deaths=None,
                average_assists=None,
                overall_kda=None,
                match_average_kda=None,
                average_gold_earned=None,
                average_cs=None,
                average_cs_per_minute=None,
                average_damage_to_champions=None,
                average_damage_per_minute=None,
                average_damage_share=None,
                average_kill_participation=None,
                average_vision_score=None,
                average_game_duration_minutes=0.0,
                champion_summaries=[],
                position_summaries=[],
                valid_sample_counts={"matches": 0},
                queue_filtered=queue_label,
                is_sample_sufficient=False,
                sample_notice=f"在 [{queue_label}] 中無有效對戰數據。",
            )

        # 基礎計數與勝率
        wins = sum(1 for m in filtered if m.player.win)
        losses = total - wins
        win_rate = round((wins / total) * 100.0, 1)

        # 計算每場單獨統計
        single_stats = [cls.calculate_single_match(m) for m in filtered]

        # 基礎擊殺/死亡/助攻平均 (排除 None)
        avg_kills = cls._safe_average([m.player.kills for m in filtered], 2)
        avg_deaths = cls._safe_average([m.player.deaths for m in filtered], 2)
        avg_assists = cls._safe_average([m.player.assists for m in filtered], 2)

        # 清楚區分兩種 KDA：
        # 1. overall_kda: 整體總計 KDA (所有完整場次之總擊殺 + 總助攻 / max(總死亡, 1))
        valid_kda_matches = [
            m for m in filtered
            if m.player.kills is not None and m.player.deaths is not None and m.player.assists is not None
        ]
        if valid_kda_matches:
            tot_k = sum(m.player.kills for m in valid_kda_matches)  # type: ignore[arg-type]
            tot_d = sum(m.player.deaths for m in valid_kda_matches)  # type: ignore[arg-type]
            tot_a = sum(m.player.assists for m in valid_kda_matches)  # type: ignore[arg-type]
            overall_kda: Optional[float] = cls.calculate_kda(tot_k, tot_d, tot_a)
        else:
            overall_kda = None

        # 2. match_average_kda: 每場 KDA 之算術平均 (排除 KDA 為 None 的場次)
        match_average_kda = cls._safe_average([s.kda for s in single_stats], 2)

        # 可選平均值計算 (排除 None，若皆為 None 則安全返回 None)
        avg_gold = cls._safe_average([m.player.gold_earned for m in filtered], 1)
        avg_cs = cls._safe_average([m.player.cs for m in filtered], 1)
        avg_damage = cls._safe_average([m.player.total_damage_to_champions for m in filtered], 1)
        avg_vision = cls._safe_average([m.player.vision_score for m in filtered], 1)
        avg_duration = round(sum(m.game_duration for m in filtered) / (total * 60.0), 1)

        avg_cs_pm = cls._safe_average([s.cs_per_minute for s in single_stats], 2)
        avg_damage_pm = cls._safe_average([s.damage_per_minute for s in single_stats], 2)
        avg_damage_share = cls._safe_average([s.damage_share for s in single_stats], 1)
        avg_kill_part = cls._safe_average([s.kill_participation for s in single_stats], 1)

        # 有效樣本數統計字典 (讓分析能辨識各維度資料完整度)
        valid_sample_counts = {
            "total_matches": total,
            "kills": sum(1 for m in filtered if m.player.kills is not None),
            "deaths": sum(1 for m in filtered if m.player.deaths is not None),
            "assists": sum(1 for m in filtered if m.player.assists is not None),
            "kda": sum(1 for s in single_stats if s.kda is not None),
            "cs": sum(1 for m in filtered if m.player.cs is not None),
            "gold_earned": sum(1 for m in filtered if m.player.gold_earned is not None),
            "total_damage_to_champions": sum(1 for m in filtered if m.player.total_damage_to_champions is not None),
            "damage_share": sum(1 for s in single_stats if s.damage_share is not None),
            "kill_participation": sum(1 for s in single_stats if s.kill_participation is not None),
            "vision_score": sum(1 for m in filtered if m.player.vision_score is not None),
        }

        # 英雄分類統計 (Champion Summaries)
        champ_groups: Dict[str, List[NormalizedMatch]] = defaultdict(list)
        for m in filtered:
            champ_groups[m.player.champion_name].append(m)

        champ_summaries: List[ChampionSummary] = []
        for champ_name, c_matches in champ_groups.items():
            c_total = len(c_matches)
            c_wins = sum(1 for m in c_matches if m.player.win)
            c_losses = c_total - c_wins
            c_win_rate = round((c_wins / c_total) * 100.0, 1)

            c_valid_kda = [
                m for m in c_matches
                if m.player.kills is not None and m.player.deaths is not None and m.player.assists is not None
            ]
            if c_valid_kda:
                ck = sum(m.player.kills for m in c_valid_kda)  # type: ignore[arg-type]
                cd = sum(m.player.deaths for m in c_valid_kda)  # type: ignore[arg-type]
                ca = sum(m.player.assists for m in c_valid_kda)  # type: ignore[arg-type]
                c_overall_kda: Optional[float] = cls.calculate_kda(ck, cd, ca)
            else:
                c_overall_kda = None

            c_single_stats = [cls.calculate_single_match(m) for m in c_matches]
            c_match_avg_kda = cls._safe_average([s.kda for s in c_single_stats], 2)

            champ_summaries.append(
                ChampionSummary(
                    champion_name=champ_name,
                    total_matches=c_total,
                    wins=c_wins,
                    losses=c_losses,
                    win_rate=c_win_rate,
                    average_kills=cls._safe_average([m.player.kills for m in c_matches], 2),
                    average_deaths=cls._safe_average([m.player.deaths for m in c_matches], 2),
                    average_assists=cls._safe_average([m.player.assists for m in c_matches], 2),
                    overall_kda=c_overall_kda,
                    match_average_kda=c_match_avg_kda,
                    average_cs=cls._safe_average([m.player.cs for m in c_matches], 1),
                    average_cs_per_minute=cls._safe_average([s.cs_per_minute for s in c_single_stats], 2),
                    average_damage=cls._safe_average([m.player.total_damage_to_champions for m in c_matches], 1),
                    valid_sample_counts={
                        "total_matches": c_total,
                        "kda": sum(1 for s in c_single_stats if s.kda is not None),
                        "cs": sum(1 for m in c_matches if m.player.cs is not None),
                        "damage": sum(1 for m in c_matches if m.player.total_damage_to_champions is not None),
                    },
                )
            )

        # 依場次降序排序
        champ_summaries.sort(key=lambda x: x.total_matches, reverse=True)

        # 位置分類統計 (Position Summaries)
        pos_groups: Dict[str, List[NormalizedMatch]] = defaultdict(list)
        for m in filtered:
            pos_groups[m.player.position].append(m)

        pos_order = ["TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY", "UNKNOWN"]
        pos_summaries: List[PositionSummary] = []

        for pos in sorted(pos_groups.keys(), key=lambda p: pos_order.index(p) if p in pos_order else 99):
            p_matches = pos_groups[pos]
            p_total = len(p_matches)
            p_wins = sum(1 for m in p_matches if m.player.win)
            p_losses = p_total - p_wins
            p_win_rate = round((p_wins / p_total) * 100.0, 1)

            p_valid_kda = [
                m for m in p_matches
                if m.player.kills is not None and m.player.deaths is not None and m.player.assists is not None
            ]
            if p_valid_kda:
                pk = sum(m.player.kills for m in p_valid_kda)  # type: ignore[arg-type]
                pd = sum(m.player.deaths for m in p_valid_kda)  # type: ignore[arg-type]
                pa = sum(m.player.assists for m in p_valid_kda)  # type: ignore[arg-type]
                p_overall_kda: Optional[float] = cls.calculate_kda(pk, pd, pa)
            else:
                p_overall_kda = None

            p_single_stats = [cls.calculate_single_match(m) for m in p_matches]
            p_match_avg_kda = cls._safe_average([s.kda for s in p_single_stats], 2)

            pos_summaries.append(
                PositionSummary(
                    position=pos,
                    total_matches=p_total,
                    wins=p_wins,
                    losses=p_losses,
                    win_rate=p_win_rate,
                    average_kills=cls._safe_average([m.player.kills for m in p_matches], 2),
                    average_deaths=cls._safe_average([m.player.deaths for m in p_matches], 2),
                    average_assists=cls._safe_average([m.player.assists for m in p_matches], 2),
                    overall_kda=p_overall_kda,
                    match_average_kda=p_match_avg_kda,
                    average_damage=cls._safe_average([m.player.total_damage_to_champions for m in p_matches], 1),
                    average_vision_score=cls._safe_average([m.player.vision_score for m in p_matches], 1),
                    valid_sample_counts={
                        "total_matches": p_total,
                        "kda": sum(1 for s in p_single_stats if s.kda is not None),
                        "damage": sum(1 for m in p_matches if m.player.total_damage_to_champions is not None),
                        "vision_score": sum(1 for m in p_matches if m.player.vision_score is not None),
                    },
                )
            )

        # 樣本信度評估
        if total < 5:
            is_sufficient = False
            notice = f"目前統計樣本較少 (共 {total} 場，少於 5 場)，指標僅供近期趨勢參考，不宜推論為穩定表現。"
        elif total < 10:
            is_sufficient = True
            notice = f"目前統計樣本一般 (共 {total} 場)，可大致反映近期競技水準。"
        else:
            is_sufficient = True
            notice = f"統計樣本充足 (共 {total} 場)，指標具備良好統計信度。"

        return MultiMatchStatistics(
            total_matches=total,
            wins=wins,
            losses=losses,
            win_rate=win_rate,
            average_kills=avg_kills,
            average_deaths=avg_deaths,
            average_assists=avg_assists,
            overall_kda=overall_kda,
            match_average_kda=match_average_kda,
            average_gold_earned=avg_gold,
            average_cs=avg_cs,
            average_cs_per_minute=avg_cs_pm,
            average_damage_to_champions=avg_damage,
            average_damage_per_minute=avg_damage_pm,
            average_damage_share=avg_damage_share,
            average_kill_participation=avg_kill_part,
            average_vision_score=avg_vision,
            average_game_duration_minutes=avg_duration,
            champion_summaries=champ_summaries,
            position_summaries=pos_summaries,
            valid_sample_counts=valid_sample_counts,
            queue_filtered=queue_label,
            is_sample_sufficient=is_sufficient,
            sample_notice=notice,
        )
