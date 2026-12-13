"""
LoL AI Analyst - 數據清洗與正規化模組 (Match Normalizer)

負責將 Riot Games Match-V5 原始 JSON 格式清洗為結構化之 NormalizedMatch。
嚴格遵守：
- 明確區分真實數值 0 與缺失值 None，非必要與必要統計欄位缺失時均保留為 None，不可誤當作 0
- 若 CS 組成欄位 (totalMinionsKilled 或 neutralMinionsKilled) 任一缺失，不直接補 0，總 CS 保留為 None
- 若必要欄位 (kills, deaths, assists 等) 缺失，不假定為 0，並標記資料品質問題 (data_quality_issues)
- 確保傷害佔比之分子與分母均採用相同欄位 (totalDamageDealtToChampions)
- 正確鎖定目標玩家 PUUID，不影響或混雜其他參與者
"""

from typing import Any, Dict, List, Optional
from utils.logger import get_logger
from analysis.exceptions import InvalidMatchDataError, ParticipantNotFoundError
from analysis.filters import get_queue_name, is_ranked_solo_duo, is_remake
from analysis.models import NormalizedMatch, NormalizedParticipant

logger = get_logger(__name__)


class MatchNormalizer:
    """比賽數據正規化處理器"""

    @staticmethod
    def _parse_int(value: Any, default: int = 0) -> int:
        """解析非統計類之基礎標識欄位 (如 teamId, queueId 等)"""
        if value is None:
            return default
        try:
            return int(value)
        except (ValueError, TypeError):
            return default

    @staticmethod
    def _parse_optional_int(value: Any) -> Optional[int]:
        """
        解析整數統計欄位：
        - 若原始資料為 None 或空字串，保留為 None（代表數據缺失）
        - 真實數值 0 正常回傳 0，絕不誤轉為 None
        - 只有在值確實存在時才進行型別轉換
        """
        if value is None:
            return None
        if isinstance(value, str) and value.strip() == "":
            return None
        try:
            return int(value)
        except (ValueError, TypeError):
            return None

    @staticmethod
    def _parse_float(value: Any, default: float = 0.0) -> float:
        """安全轉型浮點數"""
        if value is None:
            return default
        try:
            return float(value)
        except (ValueError, TypeError):
            return default

    @staticmethod
    def _normalize_position(raw_position: Optional[str]) -> str:
        """正規化位置名稱 (TOP, JUNGLE, MIDDLE, BOTTOM, UTILITY, UNKNOWN)"""
        if not raw_position:
            return "UNKNOWN"
        pos = str(raw_position).upper().strip()
        valid_positions = {"TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY"}
        if pos in valid_positions:
            return pos
        alias_map = {
            "MID": "MIDDLE",
            "BOT": "BOTTOM",
            "ADC": "BOTTOM",
            "SUPPORT": "UTILITY",
            "SUPP": "UTILITY",
        }
        return alias_map.get(pos, "UNKNOWN")

    @classmethod
    def normalize_match(cls, raw_match: Dict[str, Any], target_puuid: str) -> NormalizedMatch:
        """
        將單場原始 Match-V5 資料轉換為正規化 NormalizedMatch 物件

        Args:
            raw_match: Match-V5 原始字典
            target_puuid: 目標召喚師的 PUUID

        Returns:
            NormalizedMatch: 清洗正規化後之比賽資料

        Raises:
            InvalidMatchDataError: 資料結構損毀或缺少必要欄位
            ParticipantNotFoundError: 於比賽參與者中找不到目標 PUUID
        """
        if not isinstance(raw_match, dict):
            raise InvalidMatchDataError("比賽資料格式錯誤，預期為字典物件。")

        metadata = raw_match.get("metadata")
        info = raw_match.get("info")

        if not isinstance(metadata, dict) or not isinstance(info, dict):
            raise InvalidMatchDataError("比賽資料缺少 metadata 或 info 頂層結構。")

        participants = info.get("participants")
        if not isinstance(participants, list) or len(participants) == 0:
            raise InvalidMatchDataError("比賽 info 缺少有效的 participants 參與者清單。")

        # 1. 定位目標玩家參與者
        target_p: Optional[Dict[str, Any]] = None
        for p in participants:
            if isinstance(p, dict) and p.get("puuid") == target_puuid:
                target_p = p
                break

        if not target_p:
            raise ParticipantNotFoundError(
                f"在比賽參與者 ({len(participants)} 人) 中找不到目標玩家 PUUID。"
            )

        # 2. 提取比賽基本環境資料
        match_id = str(metadata.get("matchId") or info.get("gameId") or "UNKNOWN")
        game_mode = str(info.get("gameMode") or "UNKNOWN").upper()
        game_type = str(info.get("gameType") or "UNKNOWN")
        queue_id = cls._parse_int(info.get("queueId"), default=0)
        queue_name = get_queue_name(queue_id)
        is_ranked_solo = is_ranked_solo_duo(raw_match)

        # 處理時長（舊版本可能為毫秒，現代 Match-V5 為秒）
        raw_duration = cls._parse_float(info.get("gameDuration"), default=0.0)
        game_duration = raw_duration / 1000.0 if raw_duration > 10000 else raw_duration

        game_version = str(info.get("gameVersion") or "")
        game_creation = cls._parse_int(info.get("gameCreation"), default=0)
        game_end_timestamp = info.get("gameEndTimestamp")
        if game_end_timestamp is not None:
            game_end_timestamp = cls._parse_int(game_end_timestamp)

        early_surrender = bool(target_p.get("gameEndedInEarlySurrender", False))
        remake = is_remake(game_duration, early_surrender)

        # 3. 計算隊伍環境總計指標 (傷害分子分母必須同源：皆為 totalDamageDealtToChampions)
        target_team_id = cls._parse_int(target_p.get("teamId"), default=100)
        team_damages: List[int] = []
        team_kills_list: List[int] = []

        for p in participants:
            if isinstance(p, dict) and cls._parse_int(p.get("teamId")) == target_team_id:
                dmg = cls._parse_optional_int(p.get("totalDamageDealtToChampions"))
                if dmg is not None:
                    team_damages.append(dmg)
                k = cls._parse_optional_int(p.get("kills"))
                if k is not None:
                    team_kills_list.append(k)

        team_total_damage: Optional[int] = sum(team_damages) if team_damages else None
        team_total_kills: Optional[int] = sum(team_kills_list) if team_kills_list else None

        # 4. 清洗與正規化目標玩家數據
        data_quality_issues: List[str] = []

        # 戰績三指標：不可將缺失值轉為 0，真實 0 嚴格保留為 0
        kills = cls._parse_optional_int(target_p.get("kills"))
        deaths = cls._parse_optional_int(target_p.get("deaths"))
        assists = cls._parse_optional_int(target_p.get("assists"))

        if kills is None:
            data_quality_issues.append("kills 欄位缺失")
        if deaths is None:
            data_quality_issues.append("deaths 欄位缺失")
        if assists is None:
            data_quality_issues.append("assists 欄位缺失")

        win = bool(target_p.get("win", False))

        # 吃兵數處理：若組成欄位任一缺失，不可直接當成 0，總 CS 應保留為 None
        minions = cls._parse_optional_int(target_p.get("totalMinionsKilled"))
        neutral_minions = cls._parse_optional_int(target_p.get("neutralMinionsKilled"))
        if minions is None or neutral_minions is None:
            total_cs = None
            if minions is None and neutral_minions is not None:
                data_quality_issues.append("totalMinionsKilled 欄位缺失，無法完整計算總 CS")
            elif neutral_minions is None and minions is not None:
                data_quality_issues.append("neutralMinionsKilled 欄位缺失，無法完整計算總 CS")
            else:
                data_quality_issues.append("CS 組成欄位全部缺失")
        else:
            total_cs = minions + neutral_minions

        # 位置整合
        raw_pos = target_p.get("teamPosition") or target_p.get("individualPosition")
        normalized_pos = cls._normalize_position(raw_pos)

        # 道具欄位清單
        items = [cls._parse_int(target_p.get(f"item{i}"), 0) for i in range(7)]

        player = NormalizedParticipant(
            # 識別與基礎
            puuid=target_puuid,
            game_name=str(target_p.get("riotIdGameName") or target_p.get("summonerName") or ""),
            tag_line=str(target_p.get("riotIdTagline") or "").lstrip("#"),
            champion_id=cls._parse_int(target_p.get("championId"), 0),
            champion_name=str(target_p.get("championName") or "Unknown"),
            team_id=target_team_id,
            position=normalized_pos,
            win=win,
            
            # 戰鬥與 KDA (若缺失則保留 None)
            kills=kills,
            deaths=deaths,
            assists=assists,

            # 可選欄位 (缺失時保留 None，序列化為 null)
            role=target_p.get("role"),
            lane=target_p.get("lane"),
            total_damage_dealt=cls._parse_optional_int(target_p.get("totalDamageDealt")),
            total_damage_to_champions=cls._parse_optional_int(target_p.get("totalDamageDealtToChampions")),
            damage_taken=cls._parse_optional_int(target_p.get("totalDamageTaken")),
            gold_earned=cls._parse_optional_int(target_p.get("goldEarned")),
            gold_spent=cls._parse_optional_int(target_p.get("goldSpent")),
            total_minions_killed=minions,
            neutral_minions_killed=neutral_minions,
            cs=total_cs,
            vision_score=cls._parse_optional_int(target_p.get("visionScore")),
            wards_placed=cls._parse_optional_int(target_p.get("wardsPlaced")),
            wards_killed=cls._parse_optional_int(target_p.get("wardsKilled")),
            vision_wards_bought=cls._parse_optional_int(target_p.get("visionWardsBoughtInGame")),
            champ_level=cls._parse_optional_int(target_p.get("champLevel")),
            items=items,
            summoner1_id=cls._parse_optional_int(target_p.get("summoner1Id")),
            summoner2_id=cls._parse_optional_int(target_p.get("summoner2Id")),
            data_quality_issues=data_quality_issues,
        )

        return NormalizedMatch(
            match_id=match_id,
            game_mode=game_mode,
            game_type=game_type,
            queue_id=queue_id,
            queue_name=queue_name,
            is_ranked_solo=is_ranked_solo,
            game_duration=game_duration,
            game_version=game_version,
            game_creation=game_creation,
            game_end_timestamp=game_end_timestamp,
            is_remake=remake,
            player=player,
            team_total_kills=team_total_kills,
            team_total_damage_to_champions=team_total_damage,
            data_quality_issues=data_quality_issues,
        )

    @classmethod
    def normalize_matches(
        cls,
        raw_matches: List[Dict[str, Any]],
        target_puuid: str,
        only_ranked_solo: bool = False,
    ) -> List[NormalizedMatch]:
        """
        批次正規化對戰紀錄清單

        Args:
            raw_matches: 原始對戰資料清單
            target_puuid: 目標玩家 PUUID
            only_ranked_solo: 是否自動排除非 Ranked Solo/Duo 的比賽 (預設 False)

        Returns:
            List[NormalizedMatch]: 正規化後的比賽物件清單
        """
        normalized_list: List[NormalizedMatch] = []

        for idx, raw in enumerate(raw_matches):
            try:
                norm = cls.normalize_match(raw, target_puuid)
                if only_ranked_solo and not norm.is_ranked_solo:
                    logger.debug("忽略非單雙排積分賽對戰: %s (Queue: %s)", norm.match_id, norm.queue_id)
                    continue
                normalized_list.append(norm)
            except (InvalidMatchDataError, ParticipantNotFoundError) as e:
                logger.warning("略過無效或非目標玩家對戰 (索引: %d): %s", idx, str(e))
                continue
            except Exception as e:
                logger.error("正規化對戰資料時發生未預期錯誤 (索引: %d): %s", idx, str(e))
                continue

        return normalized_list
