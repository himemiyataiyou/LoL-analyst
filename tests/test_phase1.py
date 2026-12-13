"""
Phase 1 基礎架構單元與整合測試
驗證環境變數、設定模組、日誌機制、套件導入與安全過濾功能。
"""

import sys
from pathlib import Path

# 將專案根目錄加入 sys.path
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))


def test_package_imports():
    """驗證所有核心依賴套件是否皆能成功導入"""
    import streamlit
    import pandas
    import numpy
    import plotly
    import requests
    import dotenv

    assert streamlit.__version__ is not None
    assert pandas.__version__ is not None
    assert numpy.__version__ is not None
    assert plotly.__version__ is not None
    assert requests.__version__ is not None
    assert hasattr(dotenv, "load_dotenv")
    print("✅ [測試通過] 核心依賴套件導入正常。")


def test_settings_module():
    """驗證 settings 模組功能、金鑰遮蔽與獨立 Routing 機制"""
    from config.settings import settings

    assert settings.APP_NAME == "LoL AI Analyst"
    assert settings.APP_VERSION is not None
    
    # 測試遮蔽函式
    assert settings.mask_key("") == "未設定"
    assert settings.mask_key("12345") == "********"
    assert settings.mask_key("RGAPI-12345678-abcd") == "RGAP****abcd"

    # 驗證 Riot API 獨立 Routing 設定 (補充要求 #1)
    # 1. 台服 TW2: Account-V1 為 asia, Match-V5 為 sea
    assert settings.get_account_region("tw2") == "asia"
    assert settings.get_match_region("tw2") == "sea"
    assert settings.get_account_base_url("tw2") == "https://asia.api.riotgames.com"
    assert settings.get_match_base_url("tw2") == "https://sea.api.riotgames.com"

    # 2. 韓服 KR: Account-V1 為 asia, Match-V5 為 asia
    assert settings.get_account_region("kr") == "asia"
    assert settings.get_match_region("kr") == "asia"
    assert settings.get_account_base_url("kr") == "https://asia.api.riotgames.com"
    assert settings.get_match_base_url("kr") == "https://asia.api.riotgames.com"

    # 3. 兩者不可共用同一個設定值 (預設 TW2 的 Account 與 Match 路由不同)
    assert settings.get_account_region("tw2") != settings.get_match_region("tw2")

    summary = settings.get_status_summary()
    assert "app_name" in summary
    assert "riot_account_region" in summary
    assert "riot_match_region" in summary
    assert summary["riot_account_region"] == "asia"
    assert summary["riot_match_region"] == "sea"
    print("✅ [測試通過] 設定模組 (config.settings) 載入正常，獨立 Routing 設定符合規範，金鑰遮蔽正確。")


def test_logger_and_sensitive_filter(capsys=None):
    """驗證日誌記錄器與敏感金鑰過濾器"""
    import io
    import logging
    from utils.logger import get_logger, SensitiveDataFilter

    test_logger = get_logger("test_module")
    
    # 建立記憶體 String Stream 驗證輸出
    log_capture_string = io.StringIO()
    ch = logging.StreamHandler(log_capture_string)
    ch.setLevel(logging.INFO)
    ch.addFilter(SensitiveDataFilter())
    test_logger.addHandler(ch)

    test_msg = "呼叫 Riot API 使用 RGAPI-abcdef12-3456-7890-abcd-ef1234567890 金鑰，Groq 金鑰 gsk_abc123xyz"
    test_logger.info(test_msg)

    output = log_capture_string.getvalue()
    assert "RGAPI-abcdef12-3456-7890-abcd-ef1234567890" not in output
    assert "RGAPI-[REDACTED]" in output
    assert "gsk_abc123xyz" not in output
    assert "gsk_[REDACTED]" in output
    print("✅ [測試通過] 日誌過濾器成功遮蔽敏感 API 金鑰。")


def test_ui_components_import():
    """驗證 UI 元件模組與 app 主程式語法及導入"""
    import ui.components as ui_comp
    import app

    assert hasattr(ui_comp, "render_sidebar")
    assert hasattr(ui_comp, "render_riot_id_form")
    assert hasattr(ui_comp, "render_phase_roadmap")
    assert hasattr(ui_comp, "render_ai_analyst_preview")
    assert hasattr(app, "main")
    print("✅ [測試通過] UI 元件與 app.py 語法與導入正常。")


if __name__ == "__main__":
    print("=== 開始執行 Phase 1 測試 ===")
    test_package_imports()
    test_settings_module()
    test_logger_and_sensitive_filter()
    test_ui_components_import()
    print("=== 所有 Phase 1 測試均順利通過！ ===")
