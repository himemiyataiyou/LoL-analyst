"""
LoL AI Analyst - 應用程式主進入點

本專案為英雄聯盟玩家對戰數據分析與 AI 輔助反思平台。
Phase 1 專注於專案初始化、基礎架構、環境設定與 UI 骨幹建立。
"""

import streamlit as st
from config.settings import settings
from database import DatabaseManager, LocalUserSessionManager, UserRepository
from database.session import load_local_user_id, save_local_user_id
from utils.logger import get_logger, setup_logging
from ui.components import (
    inject_custom_css,
    render_sidebar,
)
from ui.pages import (
    render_ai_analyst_page,
    render_ai_memory_page_v2,
    render_dashboard_page,
    render_home_portal_page,
    render_match_detail_page,
    render_player_history_page,
    render_settings_page_v2,
)

# 初始化日誌系統
setup_logging()
logger = get_logger("app")


def _ensure_user_session() -> str:
    """
    初始化 SQLite 資料庫並維持開發階段應用程式 user_id 持續性。
    優先順序：st.session_state -> URL query_params ('uid') -> 本機 .streamlit/local_session.json (僅限 development 環境)。
    如此重開瀏覽器或重啟 Streamlit 後仍會自動記住本機已連接過的帳號與對戰紀錄。
    (註：此為本機開發階段身分識別，並非正式身分驗證，正式上線前需替換為登入驗證系統。)
    """
    db = DatabaseManager()
    db.initialize_schema()
    session_mgr = LocalUserSessionManager(UserRepository(db))
    local_state_file = settings.BASE_DIR / ".streamlit" / "local_session.json"

    persisted_uid = st.session_state.get("current_user_id") or st.query_params.get("uid")
    if not persisted_uid and settings.APP_ENV == "development":
        persisted_uid = load_local_user_id(local_state_file)

    user = session_mgr.resolve_or_create_user(persisted_user_id=persisted_uid)
    st.session_state["current_user_id"] = user.user_id
    st.query_params["uid"] = user.user_id
    if settings.APP_ENV == "development":
        save_local_user_id(user.user_id, local_state_file)
    return user.user_id


def main() -> None:
    """Streamlit 應用程式主函式"""
    # 設定頁面資訊
    st.set_page_config(
        page_title="LoL AI Analyst - 英雄聯盟戰績分析平台",
        page_icon="🎮",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    # 確保開發階段使用者身分與資料庫就緒
    current_user_id = _ensure_user_session()
    db = DatabaseManager()

    # 注入樣式
    inject_custom_css()

    # 渲染側邊欄並取得使用者選擇的頁面
    selected_page = render_sidebar()

    # 頁面路由分發 (召喚師連接首頁 + 六大主要頁面)
    if selected_page.startswith("🏠"):
        render_home_portal_page(db, current_user_id)
    elif selected_page.startswith("📊"):
        render_dashboard_page(db, current_user_id)
    elif selected_page.startswith("⚔️"):
        render_match_detail_page(db, current_user_id)
    elif selected_page.startswith("🧠"):
        render_ai_analyst_page(db, current_user_id)
    elif selected_page.startswith("📜"):
        render_player_history_page(db, current_user_id)
    elif selected_page.startswith("💾"):
        render_ai_memory_page_v2(db, current_user_id)
    elif selected_page.startswith("⚙️"):
        render_settings_page_v2(db, current_user_id)


def render_home_page() -> None:
    """渲染專案首頁"""
    # 專案標題與簡介
    st.markdown('<div class="hero-title">🎮 LoL AI Analyst</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="hero-subtitle">'
        '英雄聯盟玩家對戰數據分析與 AI 輔助反思平台。<br>'
        '以官方 Riot Games API 為依據，結合精確統計計算與大型語言模型，'
        '協助玩家客觀回顧對戰盲點，累積長期成長記憶。'
        '</div>',
        unsafe_allow_html=True,
    )

    # 召喚師查詢表單
    render_riot_id_form()

    st.markdown("<br>", unsafe_allow_html=True)

    # 專案開發階段說明
    render_phase_roadmap()


if __name__ == "__main__":
    logger.info("LoL AI Analyst 應用程式啟動 (環境: %s, 版本: %s)", settings.APP_ENV, settings.APP_VERSION)
    main()
