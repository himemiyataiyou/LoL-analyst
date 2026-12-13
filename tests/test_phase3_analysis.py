"""
Phase 3 數據清洗、正規化與重要特徵提取完整單元測試套件

包含：
1. 缺失資料與真實 0 嚴格區分 (真實 0 保留為 0，None 保留為 None)
2. 平均值計算排除 None 測試
3. 全數值缺失時無除以零且回傳 None 測試
4. to_dict() 保留 None 序列化為 JSON null 測試
5. 傷害佔比 (Damage Share) 分子分母同源驗證與分母為 0/缺失安全防禦
6. 算術平均 KDA (match_average_kda) 與整體累積 KDA (overall_kda) 明確區分
7. 0 死亡邊界情況 (Perfect KDA) 運算
8. Ranked Solo/Duo 篩選機制 (Queue 420 隔離)
9. 英雄分類與位置分類統計驗證
10. 空資料防禦與 Remake 判定
"""

import json
import sys
import unittest
from pathlib import Path

# 將專案根目錄加入 sys.path
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from analysis.exceptions import InvalidMatchDataError, ParticipantNotFoundError
from analysis.filters import (
    QUEUE_ARAM,
    QUEUE_RANKED_FLEX,
    QUEUE_RANKED_SOLO_DUO,
    QUEUE_SWIFTPLAY,
    filter_ranked_solo_duo,
    get_queue_name,
    is_ranked_solo_duo,
    is_remake,
)
from analysis.models import MatchStatistics, MultiMatchStatistics, NormalizedMatch
from analysis.normalizer import MatchNormalizer
from analysis.calculator import MatchCalculator


def create_mock_match(
    match_id: str = "TW2_123456",
    queue_id: int = 420,
    duration: float = 1800.0,
    target_puuid: str = "TARGET_PUUID_001",
    win: bool = True,
    kills: int = 8,
    deaths: int = 2,
    assists: int = 10,
    champ_name: str = "Ahri",
    position: str = "MIDDLE",
    minions: int = 180,
    neutral_minions: int = 20,
    damage: int = 25000,
    gold: int = 13500,
    vision: int = 35,
    team_total_kills: int = 25,
    team_total_damage: int = 75000,
) -> dict:
    """建立標準 Mock 對戰資料"""
    target_participant = {
        "puuid": target_puuid,
        "riotIdGameName": "TestPlayer",
        "riotIdTagline": "TW2",
        "summonerName": "OldSummonerName",
        "championId": 103,
        "championName": champ_name,
        "teamId": 100,
        "teamPosition": position,
        "individualPosition": position,
        "role": "SOLO",
        "lane": "MIDDLE",
        "win": win,
        "kills": kills,
        "deaths": deaths,
        "assists": assists,
        "totalDamageDealt": 120000,
        "totalDamageDealtToChampions": damage,
        "totalDamageTaken": 16000,
        "goldEarned": gold,
        "goldSpent": 12000,
        "totalMinionsKilled": minions,
        "neutralMinionsKilled": neutral_minions,
        "visionScore": vision,
        "wardsPlaced": 12,
        "wardsKilled": 4,
        "visionWardsBoughtInGame": 3,
        "champLevel": 16,
        "item0": 3089,
        "item1": 3157,
        "item2": 3020,
        "item3": 0,
        "item4": 0,
        "item5": 0,
        "item6": 3340,
        "gameEndedInEarlySurrender": False,
    }

    # 隊友 (計算隊伍傷害與擊殺)
    teammate = {
        "puuid": "TEAMMATE_PUUID_002",
        "teamId": 100,
        "kills": team_total_kills - kills if team_total_kills is not None else 0,
        "deaths": 5,
        "assists": 8,
        "totalDamageDealtToChampions": team_total_damage - damage if team_total_damage is not None else 0,
        "win": win,
    }

    return {
        "metadata": {
            "matchId": match_id,
            "participants": [target_puuid, "TEAMMATE_PUUID_002"],
        },
        "info": {
            "gameId": 123456,
            "gameMode": "CLASSIC",
            "gameType": "MATCHED_GAME",
            "queueId": queue_id,
            "gameDuration": duration,
            "gameVersion": "14.22.1",
            "gameCreation": 1700000000000,
            "gameEndTimestamp": 1700001800000,
            "participants": [target_participant, teammate],
        },
    }


class TestMissingDataAndZeroDistinction(unittest.TestCase):
    """驗證缺失資料處理與真實 0 區分 (補充要求 1)"""

    def setUp(self):
        self.target_puuid = "TARGET_PUUID_001"

    def test_genuine_zero_is_not_treated_as_missing(self):
        """1. 測試真實的 0 不會被當成缺失值 None"""
        match_data = create_mock_match(
            target_puuid=self.target_puuid,
            kills=0,
            deaths=0,
            assists=0,
            minions=0,
            neutral_minions=0,
            damage=0,
            gold=0,
            vision=0,
        )
        norm = MatchNormalizer.normalize_match(match_data, self.target_puuid)
        p = norm.player

        self.assertEqual(p.kills, 0)
        self.assertEqual(p.deaths, 0)
        self.assertEqual(p.assists, 0)
        self.assertEqual(p.cs, 0)
        self.assertEqual(p.total_damage_to_champions, 0)
        self.assertEqual(p.gold_earned, 0)
        self.assertEqual(p.vision_score, 0)

        # 驗證真實 0 均非 None
        self.assertIsNotNone(p.cs)
        self.assertIsNotNone(p.total_damage_to_champions)
        self.assertIsNotNone(p.gold_earned)
        self.assertIsNotNone(p.vision_score)

    def test_none_is_not_converted_to_zero(self):
        """2. 測試原始資料中的 None 不會被轉換成 0，而是保留為 None"""
        missing_match_data = {
            "metadata": {"matchId": "TW2_MISSING"},
            "info": {
                "queueId": 420,
                "gameDuration": 1500,
                "participants": [
                    {
                        "puuid": self.target_puuid,
                        "championName": "Jinx",
                        "teamId": 100,
                        "win": True,
                        "kills": 3,
                        "deaths": 1,
                        "assists": 2,
                        # 以下可選欄位均為 None
                        "totalDamageDealtToChampions": None,
                        "goldEarned": None,
                        "totalMinionsKilled": None,
                        "neutralMinionsKilled": None,
                        "visionScore": None,
                        "wardsPlaced": None,
                    }
                ],
            },
        }
        norm = MatchNormalizer.normalize_match(missing_match_data, self.target_puuid)
        p = norm.player

        self.assertIsNone(p.total_damage_to_champions)
        self.assertIsNone(p.gold_earned)
        self.assertIsNone(p.cs)
        self.assertIsNone(p.vision_score)
        self.assertIsNone(p.wards_placed)

    def test_safe_average_excludes_none(self):
        """3. 測試計算平均值時排除 None，且真實 0 正確納入平均"""
        # [20000, None, 30000] -> 平均應為 (20000 + 30000) / 2 = 25000.0 (排除 None)
        avg_with_none = MatchCalculator._safe_average([20000, None, 30000], round_digits=1)
        self.assertEqual(avg_with_none, 25000.0)

        # [0, 10, 20] -> 平均應為 (0 + 10 + 20) / 3 = 10.0 (0 必須納入計算)
        avg_with_zero = MatchCalculator._safe_average([0, 10, 20], round_digits=1)
        self.assertEqual(avg_with_zero, 10.0)

    def test_all_none_returns_none_safely(self):
        """4. 測試所有數值皆缺失時，不會發生除以零，亦不會錯誤回傳 0 作為真實平均值"""
        avg_all_none = MatchCalculator._safe_average([None, None, None])
        self.assertIsNone(avg_all_none)

        avg_empty = MatchCalculator._safe_average([])
        self.assertIsNone(avg_empty)

    def test_to_dict_preserves_none_as_json_null(self):
        """5. 測試 to_dict() 能正確保留 None，且 JSON 序列化輸出為 null"""
        missing_match_data = {
            "metadata": {"matchId": "TW2_NULL_TEST"},
            "info": {
                "queueId": 420,
                "gameDuration": 1500,
                "participants": [
                    {
                        "puuid": self.target_puuid,
                        "championName": "Ashe",
                        "teamId": 100,
                        "win": True,
                        "kills": 1,
                        "deaths": 1,
                        "assists": 1,
                        "totalDamageDealtToChampions": None,
                        "visionScore": None,
                    }
                ],
            },
        }
        norm = MatchNormalizer.normalize_match(missing_match_data, self.target_puuid)
        single_stats = MatchCalculator.calculate_single_match(norm)

        # 檢驗字典中保留 None
        d = single_stats.to_dict()
        self.assertIsNone(d["total_damage_to_champions"])
        self.assertIsNone(d["vision_score"])

        # 檢驗 JSON 序列化輸出為 null
        json_str = json.dumps(d)
        self.assertIn('"total_damage_to_champions": null', json_str)
        self.assertIn('"vision_score": null', json_str)

    def test_kda_when_kills_or_assists_missing_returns_none(self):
        """6. 測試 kills 或 assists 缺失時，不可當成 0 繼續計算，KDA 應安全回傳 None"""
        # calculate_kda 獨立測試
        self.assertIsNone(MatchCalculator.calculate_kda(None, 2, 5))
        self.assertIsNone(MatchCalculator.calculate_kda(5, 2, None))
        self.assertIsNone(MatchCalculator.calculate_kda(5, None, 5))
        self.assertIsNone(MatchCalculator.calculate_kda(None, None, None))

        # 整合於 Normalizer 與 Calculator 測試
        raw_match = {
            "metadata": {"matchId": "TW2_MISSING_KILLS"},
            "info": {
                "queueId": 420,
                "gameDuration": 1500,
                "participants": [
                    {
                        "puuid": self.target_puuid,
                        "teamId": 100,
                        "championName": "Ahri",
                        "win": True,
                        "kills": None,
                        "deaths": 2,
                        "assists": 8,
                    }
                ],
            },
        }
        norm = MatchNormalizer.normalize_match(raw_match, self.target_puuid)
        self.assertIn("kills 欄位缺失", norm.player.data_quality_issues)
        stats = MatchCalculator.calculate_single_match(norm)
        self.assertIsNone(stats.kda)

    def test_cs_missing_component_returns_none_and_flags_quality_issue(self):
        """7. 測試 CS 組成欄位任一缺失時，不可當成 0，總 CS 需保留為 None 並標記資料品質問題"""
        # totalMinionsKilled 缺失
        raw_match1 = {
            "metadata": {"matchId": "TW2_CS1"},
            "info": {
                "queueId": 420,
                "gameDuration": 1500,
                "participants": [
                    {
                        "puuid": self.target_puuid,
                        "teamId": 100,
                        "championName": "Ahri",
                        "totalMinionsKilled": None,
                        "neutralMinionsKilled": 20,
                    }
                ],
            },
        }
        norm1 = MatchNormalizer.normalize_match(raw_match1, self.target_puuid)
        self.assertIsNone(norm1.player.cs)
        self.assertTrue(any("totalMinionsKilled 欄位缺失" in issue for issue in norm1.player.data_quality_issues))

        # neutralMinionsKilled 缺失
        raw_match2 = {
            "metadata": {"matchId": "TW2_CS2"},
            "info": {
                "queueId": 420,
                "gameDuration": 1500,
                "participants": [
                    {
                        "puuid": self.target_puuid,
                        "teamId": 100,
                        "championName": "Ahri",
                        "totalMinionsKilled": 150,
                        "neutralMinionsKilled": None,
                    }
                ],
            },
        }
        norm2 = MatchNormalizer.normalize_match(raw_match2, self.target_puuid)
        self.assertIsNone(norm2.player.cs)
        self.assertTrue(any("neutralMinionsKilled 欄位缺失" in issue for issue in norm2.player.data_quality_issues))

        # 兩者皆缺失
        raw_match3 = {
            "metadata": {"matchId": "TW2_CS3"},
            "info": {
                "queueId": 420,
                "gameDuration": 1500,
                "participants": [
                    {
                        "puuid": self.target_puuid,
                        "teamId": 100,
                        "championName": "Ahri",
                        "totalMinionsKilled": None,
                        "neutralMinionsKilled": None,
                    }
                ],
            },
        }
        norm3 = MatchNormalizer.normalize_match(raw_match3, self.target_puuid)
        self.assertIsNone(norm3.player.cs)
        self.assertTrue(any("CS 組成欄位全部缺失" in issue for issue in norm3.player.data_quality_issues))

    def test_valid_sample_counts_recorded_in_multi_match(self):
        """8. 測試在多場統計中正確記錄各指標之有效樣本數 (valid_sample_counts)"""
        m1 = MatchNormalizer.normalize_match(
            create_mock_match(match_id="M_VAL_1", target_puuid=self.target_puuid, damage=20000, vision=30),
            self.target_puuid,
        )
        # m2 的傷害缺失
        m2_raw = create_mock_match(match_id="M_VAL_2", target_puuid=self.target_puuid, damage=15000, vision=25)
        m2_raw["info"]["participants"][0]["totalDamageDealtToChampions"] = None
        m2 = MatchNormalizer.normalize_match(m2_raw, self.target_puuid)

        # m3 的視野缺失
        m3_raw = create_mock_match(match_id="M_VAL_3", target_puuid=self.target_puuid, damage=25000, vision=40)
        m3_raw["info"]["participants"][0]["visionScore"] = None
        m3 = MatchNormalizer.normalize_match(m3_raw, self.target_puuid)

        multi_stats = MatchCalculator.calculate_multi_match([m1, m2, m3])
        self.assertEqual(multi_stats.total_matches, 3)
        self.assertEqual(multi_stats.valid_sample_counts["total_damage_to_champions"], 2)
        self.assertEqual(multi_stats.valid_sample_counts["vision_score"], 2)
        self.assertEqual(multi_stats.valid_sample_counts["kills"], 3)
        self.assertEqual(multi_stats.valid_sample_counts["cs"], 3)

    def test_normal_data_calculations_unchanged(self):
        """9. 測試正常完整資料的既有計算結果維持正確與不變"""
        raw = create_mock_match(
            target_puuid=self.target_puuid,
            kills=8,
            deaths=2,
            assists=10,
            duration=1800.0,
            minions=180,
            neutral_minions=20,
            damage=25000,
            gold=13500,
            vision=36,
            team_total_damage=100000,
            team_total_kills=30,
        )
        norm = MatchNormalizer.normalize_match(raw, self.target_puuid)
        stats = MatchCalculator.calculate_single_match(norm)

        self.assertEqual(stats.kda, 9.0)  # (8 + 10) / 2 = 9.0
        self.assertEqual(stats.cs, 200)   # 180 + 20
        self.assertEqual(stats.cs_per_minute, 6.67)  # 200 / 30.0
        self.assertEqual(stats.damage_share, 25.0)   # 25000 / 100000 * 100
        self.assertEqual(stats.kill_participation, 60.0)  # (8 + 10) / 30 * 100
        self.assertEqual(stats.vision_score_per_minute, 1.2)  # 36 / 30.0
        self.assertEqual(len(norm.player.data_quality_issues), 0)


class TestDamageShareAndFormulas(unittest.TestCase):
    """驗證傷害佔比與公式正確性 (補充要求 2)"""

    def setUp(self):
        self.target_puuid = "TARGET_PUUID_001"

    def test_damage_share_calculation_standard(self):
        """測試傷害佔比：玩家對英雄傷害 / 隊伍對英雄總傷害 * 100%"""
        # 個人傷害 25000, 隊伍總傷害 100000 -> 25.0%
        match_data = create_mock_match(
            target_puuid=self.target_puuid,
            damage=25000,
            team_total_damage=100000,
        )
        norm = MatchNormalizer.normalize_match(match_data, self.target_puuid)
        stats = MatchCalculator.calculate_single_match(norm)

        self.assertEqual(stats.damage_share, 25.0)

    def test_damage_share_zero_or_none_denominator_safe(self):
        """測試傷害佔比：分母為 0 或缺失時安全回傳 None，不可產生除以零或錯誤數值"""
        # 隊伍總傷害為 0
        zero_team_damage = create_mock_match(
            target_puuid=self.target_puuid,
            damage=0,
            team_total_damage=0,
        )
        norm_zero = MatchNormalizer.normalize_match(zero_team_damage, self.target_puuid)
        stats_zero = MatchCalculator.calculate_single_match(norm_zero)
        self.assertIsNone(stats_zero.damage_share)

        # 個人傷害缺失為 None
        match_none_dmg = {
            "metadata": {"matchId": "M_NONE_DMG"},
            "info": {
                "queueId": 420,
                "gameDuration": 1200,
                "participants": [
                    {
                        "puuid": self.target_puuid,
                        "teamId": 100,
                        "championName": "Ahri",
                        "kills": 1,
                        "deaths": 1,
                        "assists": 1,
                        "win": True,
                        "totalDamageDealtToChampions": None,
                    }
                ],
            },
        }
        norm_none = MatchNormalizer.normalize_match(match_none_dmg, self.target_puuid)
        stats_none = MatchCalculator.calculate_single_match(norm_none)
        self.assertIsNone(stats_none.damage_share)

    def test_average_kda_definitions(self):
        """測試明確定義之兩種 KDA 計算方式：overall_kda 與 match_average_kda"""
        # 建立兩場對戰：
        # 場次 1: 10/1/0 -> KDA = 10.0
        # 場次 2: 0/10/0 -> KDA = 0.0
        # 算術平均 KDA (match_average_kda): (10.0 + 0.0) / 2 = 5.0
        # 整體累積 KDA (overall_kda): (10 + 0) / max(1 + 10, 1) = 10 / 11 = 0.91
        m1 = MatchNormalizer.normalize_match(
            create_mock_match(match_id="M1", kills=10, deaths=1, assists=0, target_puuid=self.target_puuid),
            self.target_puuid,
        )
        m2 = MatchNormalizer.normalize_match(
            create_mock_match(match_id="M2", kills=0, deaths=10, assists=0, target_puuid=self.target_puuid),
            self.target_puuid,
        )

        multi_stats = MatchCalculator.calculate_multi_match([m1, m2])

        # 兩者數值不同，必須清楚區分
        self.assertEqual(multi_stats.match_average_kda, 5.0)
        self.assertEqual(multi_stats.overall_kda, 0.91)
        self.assertEqual(multi_stats.average_kda, 0.91)

    def test_kda_calculation_zero_deaths(self):
        """測試 0 死亡邊界情況 (Perfect KDA 防禦除以 0): (K + A) / 1"""
        # 5 殺 0 死 7 助攻 -> (5 + 7) / max(0, 1) = 12.0
        match = MatchNormalizer.normalize_match(
            create_mock_match(kills=5, deaths=0, assists=7, target_puuid=self.target_puuid),
            self.target_puuid,
        )
        stats = MatchCalculator.calculate_single_match(match)
        self.assertEqual(stats.kda, 12.0)


class TestRankedSoloDuoAndBreakdowns(unittest.TestCase):
    """驗證 Ranked Solo/Duo 篩選與分類統計"""

    def setUp(self):
        self.target_puuid = "TARGET_PUUID_001"
        self.match_solo1 = MatchNormalizer.normalize_match(
            create_mock_match(match_id="S1", queue_id=QUEUE_RANKED_SOLO_DUO, target_puuid=self.target_puuid, champ_name="Ahri", position="MIDDLE", win=True, duration=1800.0),
            self.target_puuid,
        )
        self.match_solo2 = MatchNormalizer.normalize_match(
            create_mock_match(match_id="S2", queue_id=QUEUE_RANKED_SOLO_DUO, target_puuid=self.target_puuid, champ_name="Ahri", position="MIDDLE", win=False, duration=1500.0),
            self.target_puuid,
        )
        self.match_flex = MatchNormalizer.normalize_match(
            create_mock_match(match_id="F1", queue_id=QUEUE_RANKED_FLEX, target_puuid=self.target_puuid, champ_name="Zed", position="MIDDLE", win=True),
            self.target_puuid,
        )
        self.match_aram = create_mock_match(match_id="A1", queue_id=QUEUE_ARAM, target_puuid=self.target_puuid)
        self.match_swift = create_mock_match(match_id="W1", queue_id=QUEUE_SWIFTPLAY, target_puuid=self.target_puuid)

    def test_filter_excludes_non_ranked_solo_modes(self):
        """測試彈性積分、ARAM、Swiftplay 不會混入單雙排積分賽統計"""
        raw_list = [self.match_aram, self.match_swift]
        filtered = filter_ranked_solo_duo(raw_list)
        self.assertEqual(len(filtered), 0)

        all_matches = [self.match_solo1, self.match_solo2, self.match_flex]
        multi_stats = MatchCalculator.calculate_multi_match(all_matches, queue_filter=QUEUE_RANKED_SOLO_DUO)

        self.assertEqual(multi_stats.total_matches, 2)
        self.assertEqual(multi_stats.wins, 1)
        self.assertEqual(multi_stats.losses, 1)
        self.assertEqual(multi_stats.win_rate, 50.0)
        # 英雄池中僅有 Ahri，Zed 不得出現
        champ_names = [c.champion_name for c in multi_stats.champion_summaries]
        self.assertIn("Ahri", champ_names)
        self.assertNotIn("Zed", champ_names)

    def test_champion_and_position_breakdown(self):
        """測試英雄與位置統計計算正確性"""
        m_jg = MatchNormalizer.normalize_match(
            create_mock_match(match_id="S3", queue_id=QUEUE_RANKED_SOLO_DUO, target_puuid=self.target_puuid, champ_name="LeeSin", position="JUNGLE", win=True),
            self.target_puuid,
        )
        multi_stats = MatchCalculator.calculate_multi_match([self.match_solo1, self.match_solo2, m_jg], queue_filter=QUEUE_RANKED_SOLO_DUO)

        self.assertEqual(multi_stats.total_matches, 3)
        self.assertEqual(len(multi_stats.champion_summaries), 2)
        self.assertEqual(len(multi_stats.position_summaries), 2)

    def test_remake_and_exceptions(self):
        """測試 Remake 判定與結構無效例外"""
        self.assertTrue(is_remake(180, early_surrender=False))
        self.assertFalse(is_remake(1200, early_surrender=False))

        with self.assertRaises(ParticipantNotFoundError):
            MatchNormalizer.normalize_match(self.match_aram, "WRONG_PUUID")

        with self.assertRaises(InvalidMatchDataError):
            MatchNormalizer.normalize_match({}, self.target_puuid)


if __name__ == "__main__":
    unittest.main()
