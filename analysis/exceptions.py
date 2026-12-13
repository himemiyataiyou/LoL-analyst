"""
LoL AI Analyst - 數據分析模組專屬例外類別
"""


class AnalysisError(Exception):
    """數據分析模組基礎例外"""
    pass


class InvalidMatchDataError(AnalysisError):
    """比賽原始資料結構不完整或損毀"""
    pass


class ParticipantNotFoundError(AnalysisError):
    """於比賽參與者清單中無法找到指定玩家之 PUUID"""
    pass
