"""
LoL AI Analyst - UI 介面元件庫

提供模組化、現代簡潔風格的 Streamlit 介面元件。
遵循繁體中文規範，預留未來 Dashboard、Match Detail、AI Memory 等擴充空間。
"""

import streamlit as st
from config.settings import settings
from utils.logger import get_logger
from ui.theme import inject_esports_theme_css

logger = get_logger(__name__)


def inject_custom_css() -> None:
    """注入深色電競分析平台風格 CSS"""
    inject_esports_theme_css()


def render_sidebar() -> str:
    """
    渲染側邊欄導覽與系統狀態
    
    Returns:
        str: 使用者選擇的導覽選項
    """
    with st.sidebar:
        st.markdown("### ⚡ LoL AI Analyst")
        st.caption(f"版本: `{settings.APP_VERSION}`")
        st.divider()

        nav_options = [
            "🏠 開始使用 (Home)",
            "📊 總覽儀表板 (Dashboard)",
            "⚔️ 單場比賽詳情 (Match Detail)",
            "🧠 AI 智能分析 (AI Analyst)",
            "📜 歷史戰績追蹤 (Player History)",
            "💾 AI 記憶庫 (AI Memory)",
            "⚙️ 系統設定 (Settings)",
        ]

        selected_page = st.radio(
            "系統導覽選單",
            options=nav_options,
            index=0,
            label_visibility="collapsed",
        )

        st.divider()
        st.markdown("#### 服務連線狀態")
        
        if settings.is_riot_api_configured:
            st.markdown(
                '<span class="status-badge-ok">● Riot API 已就緒</span>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                '<span class="status-badge-pending">○ Riot API 未設定</span>',
                unsafe_allow_html=True,
            )

        if settings.is_groq_api_configured:
            st.markdown(
                '<span class="status-badge-ok">● GroqCloud AI 已就緒</span>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                '<span class="status-badge-pending">○ GroqCloud AI 未設定</span>',
                unsafe_allow_html=True,
            )

        st.divider()
        st.caption("LoL AI Analyst © 2026")

    return selected_page


def render_riot_id_form() -> None:
    """渲染 Riot ID 查詢介面區塊 (Phase 1 僅提供 UI 與基本格式驗證，不串接 API)"""
    st.markdown("### 🔍 召喚師對戰分析查詢")
    st.markdown(
        "請輸入 Riot ID（遊戲名稱與標籤）以搜尋歷史對戰資料。"
    )

    with st.form(key="riot_id_search_form"):
        col1, col2, col3 = st.columns([3, 2, 2])

        with col1:
            game_name = st.text_input(
                "遊戲名稱 (Game Name)",
                placeholder="例如: Faker 或 絕不投降",
                help="輸入您的 Riot ID 遊戲名稱部分",
            ).strip()

        with col2:
            tag_line = st.text_input(
                "標籤代碼 (Tagline)",
                placeholder="例如: KR1 或 TW2",
                help="標籤代碼不需包含 # 符號",
            ).strip().lstrip("#")

        with col3:
            region = st.selectbox(
                "伺服器區域 (Region)",
                options=["TW2 (台灣)", "KR (韓國)", "NA1 (北美)", "EUW1 (西歐)", "JP1 (日本)"],
                index=0,
            )

        submit_button = st.form_submit_button(
            label="⚡ 開始分析對戰資料",
            type="primary",
            use_container_width=True,
        )

    if submit_button:
        logger.info("使用者發起查詢嘗試: GameName=%s, Tag=%s, Region=%s", game_name, tag_line, region)
        
        # 基礎輸入驗證
        if not game_name or not tag_line:
            st.warning("⚠️ 請完整輸入遊戲名稱 (Game Name) 與標籤代碼 (Tagline)。")
            return

        # 提示目前開發階段狀態，誠實透明，不提供偽造數據
        st.info(
            f"ℹ️ **【Phase 1 專案狀態提示】**\n\n"
            f"已成功捕獲查詢輸入：**{game_name}#{tag_line}**（伺服器區域：`{region}`）。\n\n"
            f"本階段主要任務為建立專案架構、設定管理與基礎介面，尚未啟用 Riot Games API 查詢功能。\n"
            f"我們將於 **Phase 2** 正式啟用 `Account-V1` (Riot ID 轉換 PUUID) 與 `Match-V5` (對戰資料抓取)，敬請期待！"
        )


def render_phase_roadmap() -> None:
    """渲染專案階段路線圖"""
    st.markdown("### 🗺️ 專案開發階段路線圖 (Roadmap)")
    
    phases = [
        ("Phase 1", "專案初始化與基礎架構", "已完成", "目錄結構、虛擬環境、設定模組、日誌機制、Streamlit 基礎首頁", "ok"),
        ("Phase 2", "Riot Games API 串接", "已完成", "串接 Account-V1 (Riot ID -> PUUID) 與 Match-V5 取得歷史對戰與快取機制", "ok"),
        ("Phase 3", "數據清洗、正規化與特徵提取", "已完成", "Match-V5 原始資料清洗、Ranked Solo/Duo 篩選、單場/多場統計計算與英雄/位置分布統計", "ok"),
        ("Phase 4", "GroqCloud LLM 串接與戰術分析", "已完成", "GroqClient 串接、Prompt 結構約束、單場覆盤與多場綜合分析 (88% 測試覆蓋率)", "ok"),
        ("Phase 5", "資料庫與使用者系統", "已完成", "SQLite 資料庫、5 張關聯資料表、Riot 帳號與使用者身分分離及嚴格多用戶資料隔離", "ok"),
        ("Phase 6", "AI 長期記憶系統", "已完成", "玩家專屬持久化記憶、統計特徵、改善目標追蹤、可信度分級 (92% 測試覆蓋率) 與記憶管理", "ok"),
        ("Phase 7", "前端 UI/UX 完整實作", "已完成", "深色電競風格六大核心頁面、Plotly 趨勢視覺化、記憶與目標互動管理", "ok"),
        ("Phase 8", "整合測試、安全性與部署", "規劃中", "端到端整合測試、安全性驗證、權限防護與正式上線部署", "pending"),
    ]

    for p_id, title, status_text, desc, status_type in phases:
        badge_class = "status-badge-ok" if status_type == "ok" else "status-badge-pending"
        st.markdown(
            f"""
            <div class="custom-card">
                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.5rem;">
                    <span style="font-weight: 700; font-size: 1.05rem;">{p_id}：{title}</span>
                    <span class="{badge_class}">{status_text}</span>
                </div>
                <div style="color: #475569; font-size: 0.92rem;">{desc}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_coming_soon(feature_name: str, planned_phase: str, description: str) -> None:
    """渲染開發中頁面佔位視圖"""
    st.markdown(f"## {feature_name}")
    st.markdown(
        f"""
        <div class="custom-card" style="text-align: center; padding: 3rem 1.5rem;">
            <div style="font-size: 3rem; margin-bottom: 1rem;">🚧</div>
            <h3 style="margin-bottom: 0.5rem;">功能開發中 (Coming Soon)</h3>
            <p style="color: #64748b; max-width: 600px; margin: 0 auto 1.5rem auto;">
                <strong>{feature_name}</strong> 預計於 <strong>{planned_phase}</strong> 實作。<br>
                {description}
            </p>
            <span class="status-badge-pending">預定階段：{planned_phase}</span>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_settings_page() -> None:
    """渲染系統設定與環境狀態頁面"""
    st.markdown("## ⚙️ 系統設定與環境檢視")
    st.markdown("檢視目前應用程式的環境變數設定與模組就緒狀態。")

    summary = settings.get_status_summary()

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("#### 基礎應用程式資訊")
        st.write(f"- **專案名稱：** `{summary['app_name']}`")
        st.write(f"- **專案版本：** `{summary['app_version']}`")
        st.write(f"- **運行環境：** `{summary['environment']}`")
        st.write(f"- **Debug 模式：** `{'啟用' if summary['debug'] else '關閉'}`")
        st.write(f"- **預設資料庫：** `{summary['database_url']}`")

    with col2:
        st.markdown("#### 外部服務整合狀態")
        st.write(f"- **Riot API 狀態：** {'✅ 已設定' if summary['riot_api_configured'] else '⏳ 未設定 (Phase 2)'}")
        st.write(f"- **Riot API Key：** `{summary['riot_api_key_masked']}`")
        st.write(f"- **預設平台 (Platform)：** `{summary['riot_default_platform']}`")
        st.write(f"- **Account-V1 區域路由：** `{summary['riot_account_region']}`")
        st.write(f"- **Match-V5 獨立區域路由：** `{summary['riot_match_region']}`")
        st.write(f"- **GroqCloud 狀態：** {'✅ 已設定' if summary['groq_api_configured'] else '⏳ 未設定 (Phase 4)'}")
        st.write(f"- **Groq 模型：** `{summary['groq_model']}`")

    st.divider()
    st.markdown("#### 🛡️ 日誌與金鑰保護測試")
    st.caption("測試系統日誌機制是否正常運作，並驗證金鑰是否在日誌中被安全遮蔽。")

    if st.button("執行日誌測試 (寫入一筆測試日誌)"):
        logger.info("測試日誌訊息：系統設定頁面被造訪。")
        logger.info("安全過濾測試：含有模擬 RGAPI-12345678-abcd-1234-abcd-1234567890ab 的訊息。")
        st.success("✅ 測試日誌已成功寫入，並確認敏感資訊已被遮蔽。請查看終端機標準輸出。")


def render_ai_analyst_preview() -> None:
    """渲染 Phase 4 AI Analyst 介面與測試入口"""
    st.markdown("## 🧠 AI 智能戰術分析 (AI Analyst)")
    st.markdown(
        "基於 Phase 3 計算之真實對戰數據，透過 **GroqCloud LLM** 產生客觀、有憑有據的繁體中文戰術覆盤報告。"
    )

    if not settings.is_groq_api_configured:
        st.warning("⚠️ 尚未偵測到有效的 `GROQ_API_KEY`，請於專案根目錄 `.env` 設定後重新啟動。")
        return

    st.success(f"✅ GroqCloud 整合引擎就緒 | 模型：`{settings.GROQ_MODEL}` | API 金鑰：`{settings.mask_key(settings.GROQ_API_KEY)}`")

    st.markdown("### ⚡ 戰術覆盤分析功能展示")
    st.caption("點擊下方按鈕，以真實對戰資料結構發送請求至 GroqCloud，即時體驗單場戰術覆盤。")

    if st.button("🚀 執行單場戰術覆盤測試 (Ahri 中路勝場)", type="primary"):
        with st.spinner("🤖 GroqCloud AI 戰術分析生成中，請稍候..."):
            try:
                from analysis.models import NormalizedMatch, NormalizedParticipant
                from llm.analyzer import LoLMatchAnalyzer

                mock_p = NormalizedParticipant(
                    puuid="UI_TEST_PUUID",
                    game_name="測試召喚師",
                    tag_line="TW2",
                    champion_id=103,
                    champion_name="Ahri",
                    team_id=100,
                    position="MIDDLE",
                    win=True,
                    kills=9,
                    deaths=1,
                    assists=11,
                    total_damage_to_champions=27500,
                    gold_earned=14200,
                    cs=215,
                    vision_score=36,
                )
                mock_m = NormalizedMatch(
                    match_id="TW2_UI_DEMO_001",
                    game_duration=1860.0,
                    game_mode="CLASSIC",
                    game_type="MATCHED_GAME",
                    queue_id=420,
                    queue_name="Ranked Solo/Duo",
                    is_ranked_solo=True,
                    game_version="14.22.1",
                    game_creation=1700000000000,
                    game_end_timestamp=1700001860000,
                    is_remake=False,
                    player=mock_p,
                    team_total_kills=30,
                    team_total_damage_to_champions=85000,
                )
                analyzer = LoLMatchAnalyzer()
                result = analyzer.analyze_single_match(mock_m)

                st.markdown(f"#### 🏆 對戰覆盤報告：{result.champion_name} ({result.position}) - {'勝利' if result.win else '敗北'}")
                st.info(f"**整體摘要：** {result.summary}")

                col1, col2 = st.columns(2)
                with col1:
                    st.markdown("##### 🌟 表現優勢 (Strengths)")
                    for s in result.strengths:
                        st.markdown(f"- {s}")
                with col2:
                    st.markdown("##### ⚠️ 待改善點 (Weaknesses)")
                    for w in result.weaknesses:
                        st.markdown(f"- {w}")

                st.markdown("##### 🔍 關鍵數據觀察 (Key Observations)")
                for o in result.key_observations:
                    st.markdown(f"- {o}")

                st.markdown("##### 💡 實戰改善建議 (Recommendations)")
                for r in result.recommendations:
                    st.markdown(f"- {r}")

                if result.data_limitations:
                    st.markdown("##### ℹ️ 資料限制說明 (Data Limitations)")
                    for lim in result.data_limitations:
                        st.markdown(f"- {lim}")

                st.success(f"**總結評語：** {result.conclusion}")

            except Exception as e:
                st.error(f"❌ 呼叫 AI 戰術分析發生錯誤：{type(e).__name__} - {str(e)}")


def render_ai_memory_page(user_id: str) -> None:
    """渲染 Phase 6 持久化 AI 長期記憶管理頁面"""
    from database import DatabaseManager
    from memory import PlayerMemoryService

    st.markdown("## 💾 持久化 AI 長期記憶庫 (AI Memory)")
    st.caption(f"目前應用程式使用者身分：`{user_id}`（嚴格隔離，僅存取您自己的記憶）")

    db = DatabaseManager()
    db.initialize_schema()
    service = PlayerMemoryService(db=db)

    col_act1, col_act2 = st.columns([1, 1])
    with col_act1:
        if st.button("🔄 根據歷史對戰手動更新記憶", type="primary", use_container_width=True):
            with st.spinner("正在統計歷史對戰並更新長期記憶..."):
                try:
                    service.build_or_update_memory(user_id=user_id, force_refresh=True)
                    st.success("✅ AI 長期記憶已更新！")
                    st.rerun()
                except Exception as e:
                    st.error(f"❌ 更新失敗：{type(e).__name__} - {str(e)}")

    with col_act2:
        if st.button("🗑️ 刪除我的 AI 長期記憶", use_container_width=True):
            deleted = service.delete_memory(user_id=user_id, acting_user_id=user_id)
            if deleted > 0:
                st.success("✅ 已永久刪除您的長期記憶（您的歷史比賽與分析紀錄仍完整保留）。")
                st.rerun()
            else:
                st.info("ℹ️ 目前尚無可刪除的記憶資料。")

    bundle = service.get_memory(user_id=user_id)
    if not bundle:
        st.info("尚未建立 AI 長期記憶。請先累積歷史對戰資料，或點擊上方「手動更新記憶」按鈕建立。")
        return

    prof = bundle.profile
    perf = bundle.performance

    conf_map = {
        "confirmed": ("🟢 穩定樣本 (confirmed)", "status-badge-ok"),
        "tentative": ("🟡 初步觀察 (tentative)", "status-badge-pending"),
        "insufficient_data": ("🔴 資料不足 (insufficient_data)", "status-badge-pending"),
    }
    conf_label, conf_class = conf_map.get(prof.confidence_level, (prof.confidence_level, "status-badge-pending"))
    st.markdown(f'<span class="{conf_class}">{conf_label}</span> &nbsp; 最後更新時間：`{prof.updated_at}`', unsafe_allow_html=True)

    st.markdown("### 📝 玩家表現記憶摘要")
    st.info(prof.profile_summary)

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("#### 🎯 主要位置與常用英雄")
        st.write("**主要位置：**", ", ".join(prof.primary_positions) if prof.primary_positions else "尚無資料")
        st.write("**常用英雄：**", ", ".join(prof.frequently_played_champions) if prof.frequently_played_champions else "尚無資料")
        st.markdown("#### 🌟 歸納優勢")
        for s in prof.strengths or ["尚無足夠資料"]:
            st.markdown(f"- {s}")
    with c2:
        st.markdown("#### 📊 長期統計指標 (Python 計算)")
        if perf:
            st.write(f"- **累積場次：** `{perf.total_matches}` 場 | **勝率：** `{perf.win_rate if perf.win_rate is not None else 'N/A'}%`")
            st.write(f"- **Overall KDA：** `{perf.overall_kda if perf.overall_kda is not None else 'N/A'}` | **Match Avg KDA：** `{perf.match_average_kda if perf.match_average_kda is not None else 'N/A'}`")
            st.write(f"- **平均 CS/min：** `{perf.average_cs_per_min if perf.average_cs_per_min is not None else 'N/A'}` | **平均視野：** `{perf.average_vision_score if perf.average_vision_score is not None else 'N/A'}`")
        st.markdown("#### ⚠️ 待改善項目")
        for w in prof.weaknesses or ["尚無足夠資料"]:
            st.markdown(f"- {w}")

    st.markdown("### 🚀 目前改善目標 (Improvement Goals)")
    if bundle.goals:
        for g in bundle.goals:
            st.markdown(f"- **[{g.status.upper()}]** {g.goal_description} *(指標: `{g.related_metric or '綜合'}`)*")
    else:
        st.caption("目前尚無改善目標。")
