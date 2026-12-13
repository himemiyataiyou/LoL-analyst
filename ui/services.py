"""
LoL AI Analyst - UI 業務協調服務層 (UI Services)

將資料讀取、Riot API 同步、Phase 3 統計計算、Phase 4 LLM 呼叫與 Phase 6 記憶操作
與 Streamlit 前端顯示分離，確保元件乾淨、易於測試且嚴格遵守 user_id 隔離。
"""

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from analysis.calculator import MatchCalculator
from analysis.models import MatchStatistics, MultiMatchStatistics, NormalizedMatch
from analysis.normalizer import MatchNormalizer
from api.account_v1 import AccountV1Client
from api.match_v5 import MatchV5Client
from config.settings import settings
from database import (
    AIAnalysisRecord,
    AnalysisRepository,
    DatabaseManager,
    MatchRepository,
    RiotAccountRecord,
    RiotAccountRepository,
    UserMatchRecord,
)
from llm.analyzer import LoLMatchAnalyzer
from llm.schemas import MultiMatchAnalysis, SingleMatchAnalysis
from memory import PlayerMemoryBundle, PlayerMemoryService
from utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class UserDashboardData:
    """整合使用者所有頁面的後端唯讀資料包"""
    user_id: str
    accounts: List[RiotAccountRecord]
    match_records: List[UserMatchRecord]
    normalized_matches: List[NormalizedMatch]
    multi_stats: Optional[MultiMatchStatistics]
    analyses: List[AIAnalysisRecord]
    memory_bundle: Optional[PlayerMemoryBundle]


def load_user_dashboard_data(
    db: DatabaseManager,
    user_id: str,
    account_id: Optional[str] = None,
    match_limit: int = 50,
) -> UserDashboardData:
    """
    載入指定使用者名下的帳號、對戰紀錄、統計指標、AI 分析與長期記憶。
    所有查詢皆嚴格限定於該 user_id。
    """
    account_repo = RiotAccountRepository(db)
    match_repo = MatchRepository(db)
    analysis_repo = AnalysisRepository(db)
    memory_service = PlayerMemoryService(db)

    accounts = account_repo.list_user_accounts(user_id=user_id)
    records = match_repo.list_user_matches(
        user_id=user_id,
        account_id=account_id,
        limit=match_limit,
    )
    normalized_matches = [match_repo.to_normalized_match(r) for r in records]

    multi_stats: Optional[MultiMatchStatistics] = None
    if normalized_matches:
        multi_stats = MatchCalculator.calculate_multi_match(normalized_matches, queue_filter=None)

    analyses = analysis_repo.list_user_analyses(user_id=user_id, limit=20)
    memory_bundle = memory_service.get_memory(user_id=user_id, account_id=account_id)

    return UserDashboardData(
        user_id=user_id,
        accounts=accounts,
        match_records=records,
        normalized_matches=normalized_matches,
        multi_stats=multi_stats,
        analyses=analyses,
        memory_bundle=memory_bundle,
    )


def bind_and_sync_riot_account(
    db: DatabaseManager,
    user_id: str,
    game_name: str,
    tag_line: str,
    platform: str = "tw2",
    match_count: int = 10,
    account_client: Optional[AccountV1Client] = None,
    match_client: Optional[MatchV5Client] = None,
) -> Tuple[RiotAccountRecord, int]:
    """
    透過 Riot API 查詢並綁定帳號至指定 user_id，同時抓取近期比賽保存至資料庫。

    Returns:
        Tuple[RiotAccountRecord, int]: (綁定帳號紀錄, 成功同步之比賽場數)
    """
    acc_cli = account_client or AccountV1Client()
    m_cli = match_client or MatchV5Client()
    acc_repo = RiotAccountRepository(db)
    match_repo = MatchRepository(db)

    # 1. 呼叫 Account-V1 取得 PUUID
    account_info = acc_cli.get_account_by_riot_id(game_name, tag_line, platform=platform)
    puuid = account_info["puuid"]
    resolved_name = account_info.get("gameName", game_name)
    resolved_tag = account_info.get("tagLine", tag_line)

    # 2. 檢查該使用者是否已綁定此 PUUID
    existing_accounts = acc_repo.list_user_accounts(user_id)
    target_account: Optional[RiotAccountRecord] = None
    for a in existing_accounts:
        if a.puuid == puuid:
            target_account = a
            break

    if target_account is None:
        target_account = acc_repo.bind_account(
            user_id=user_id,
            game_name=resolved_name,
            tag_line=resolved_tag,
            puuid=puuid,
            region=platform,
        )

    # 3. 抓取近期比賽並正規化保存 (預設優先抓取單雙排 queue=420，若無則抓一般最近對戰)
    match_ids = m_cli.get_match_ids_by_puuid(puuid, platform=platform, count=match_count)
    synced_count = 0
    for mid in match_ids:
        try:
            raw_match = m_cli.get_match_detail(mid, platform=platform)
            match_repo.save_raw_match(raw_match)
            norm = MatchNormalizer.normalize_match(raw_match, target_puuid=puuid)
            match_repo.save_user_match(user_id=user_id, account_id=target_account.account_id, normalized_match=norm)
            synced_count += 1
        except Exception as e:
            logger.warning("同步比賽 %s 時略過異常: %s", mid, str(e))

    return target_account, synced_count


def run_single_match_analysis_and_save(
    db: DatabaseManager,
    user_id: str,
    normalized_match: NormalizedMatch,
    account_id: Optional[str] = None,
    memory_bundle: Optional[PlayerMemoryBundle] = None,
    analyzer: Optional[LoLMatchAnalyzer] = None,
) -> SingleMatchAnalysis:
    """執行單場 AI 分析（可選納入長期記憶）並持久化保存至 ai_analyses"""
    llm_analyzer = analyzer or LoLMatchAnalyzer()
    stats = MatchCalculator.calculate_single_match(normalized_match)
    result = llm_analyzer.analyze_single_match(
        match=normalized_match,
        stats=stats,
        memory_context=memory_bundle,
    )
    AnalysisRepository(db).save_analysis(
        user_id=user_id,
        analysis=result,
        model_name=llm_analyzer.client.model or settings.GROQ_MODEL,
        account_id=account_id,
        match_id=normalized_match.match_id,
    )
    return result


def run_multi_match_analysis_and_save(
    db: DatabaseManager,
    user_id: str,
    normalized_matches: List[NormalizedMatch],
    queue_filter: Optional[int] = None,
    account_id: Optional[str] = None,
    memory_bundle: Optional[PlayerMemoryBundle] = None,
    analyzer: Optional[LoLMatchAnalyzer] = None,
) -> MultiMatchAnalysis:
    """執行多場 AI 綜合趨勢分析（可選納入長期記憶）並持久化保存至 ai_analyses"""
    llm_analyzer = analyzer or LoLMatchAnalyzer()
    result = llm_analyzer.analyze_multi_match(
        target=normalized_matches,
        queue_filter=queue_filter,
        memory_context=memory_bundle,
    )
    AnalysisRepository(db).save_analysis(
        user_id=user_id,
        analysis=result,
        model_name=llm_analyzer.client.model or settings.GROQ_MODEL,
        account_id=account_id,
        match_ids=[m.match_id for m in normalized_matches],
    )
    return result
