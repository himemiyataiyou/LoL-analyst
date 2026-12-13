"""
LoL AI Analyst - 日誌記錄機制模組

提供標準化、可重複使用的日誌記錄器。
內建機密資訊過濾器，嚴禁在日誌中輸出任何 API Key 或敏感憑證。
"""

import logging
import re
import sys
from typing import Optional
from config.settings import settings


class SensitiveDataFilter(logging.Filter):
    """
    過濾日誌訊息中的敏感資訊（例如 Riot API Key、Groq API Key 等）。
    """
    # 匹配常見 API Key 與 Bearer Token 模式
    PATTERNS = [
        (re.compile(r"RGAPI-[0-9a-fA-F-]+", re.IGNORECASE), "RGAPI-[REDACTED]"),
        (re.compile(r"gsk_[0-9a-zA-Z_-]+", re.IGNORECASE), "gsk_[REDACTED]"),
        (re.compile(r"Bearer\s+[0-9a-zA-Z_.-]+", re.IGNORECASE), "Bearer [REDACTED]"),
        (re.compile(r"api[-_]?key\s*=\s*['\"][^'\"]+['\"]", re.IGNORECASE), "api_key=[REDACTED]"),
    ]

    @classmethod
    def _redact_text(cls, text: str) -> str:
        for pattern, repl in cls.PATTERNS:
            text = pattern.sub(repl, text)
        return text

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = self._redact_text(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    self._redact_text(arg) if isinstance(arg, str) else arg
                    for arg in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: self._redact_text(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
        return True


def setup_logging(level: Optional[int] = None) -> None:
    """
    初始化全域日誌配置
    """
    if level is None:
        level = logging.DEBUG if settings.DEBUG else logging.INFO

    root_logger = logging.getLogger()
    
    # 避免重複添加 Handler
    if not root_logger.handlers:
        root_logger.setLevel(level)

        # 終端輸出格式
        formatter = logging.Formatter(
            fmt="[%(asctime)s] [%(levelname)s] [%(name)s]: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(level)
        console_handler.setFormatter(formatter)
        console_handler.addFilter(SensitiveDataFilter())

        root_logger.addHandler(console_handler)


def get_logger(name: str) -> logging.Logger:
    """
    取得具備敏感資料過濾機制的模組專用 Logger

    Args:
        name: 模組名稱，通常傳入 __name__

    Returns:
        logging.Logger: 設定完成的日誌記錄器
    """
    setup_logging()
    logger = logging.getLogger(name)
    # 確保每個 logger 都有敏感資料過濾器
    if not any(isinstance(f, SensitiveDataFilter) for f in logger.filters):
        logger.addFilter(SensitiveDataFilter())
    return logger
