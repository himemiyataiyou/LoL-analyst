"""
LoL AI Analyst - 六大核心前端頁面模組 (UI Pages)

實作 Phase 7 完整電競風格 UI/UX：
1. Dashboard — 個人總覽
2. Match Detail — 單場比賽詳情
3. AI Analyst — AI 戰術分析 (單場/多場 + 長期記憶對照)
4. Player History — 歷史表現與趨勢圖表 (Plotly)
5. AI Memory — 持久化 AI 長期記憶與改善目標管理
6. Settings — 系統設定、Riot 帳號綁定與資料管理

嚴格遵守：
- 所有數據來自 Python 統計與資料庫，絕不編造假數字
- None 顯示為「無資料」，絕不顯示為 0
- 嚴格遵守 user_id 資料隔離
- 不顯示真實 API Key
"""

from typing import Any, Dict, List, Optional
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from analysis.calculator import MatchCalculator
from analysis.filters import QUEUE_RANKED_SOLO_DUO, filter_ranked_solo_duo
from analysis.models import MatchStatistics, NormalizedMatch
from config.settings import settings
from database import DatabaseManager, RiotAccountRepository
from llm.schemas import MultiMatchAnalysis, SingleMatchAnalysis
from memory import MemoryRepository, PlayerMemoryService
from ui.services import (
    UserDashboardData,
    bind_and_sync_riot_account,
    load_user_dashboard_data,
    run_multi_match_analysis_and_save,
    run_single_match_analysis_and_save,
)
from ui.theme import (
    format_duration_minutes,
    format_metric,
    format_timestamp_ms,
    get_plotly_dark_layout,
    render_kpi_card,
)


# ==================== 0. Home Portal — 召喚師連接入口 ====================

def render_home_portal_page(db: DatabaseManager, user_id: str) -> None:
    """渲染科技感召喚師登入/連接入口首頁（不顯示開發階段 Roadmap）"""
    st.markdown('<div class="hero-title">⚡ LoL AI Analyst</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="hero-subtitle">'
        '英雄聯盟數據分析與 AI 戰術覆盤平台。<br>'
        '輸入您的 Riot ID 即可同步對戰紀錄、檢視客觀數據視覺化，並獲得專屬繁體中文 AI 教練建議。'
        '</div>',
        unsafe_allow_html=True,
    )

    data = load_user_dashboard_data(db, user_id)

    # 顯示跨 rerun 保留的操作結果提示 (避免 st.rerun 吃掉成功/警告訊息)
    flash_ok = st.session_state.pop("portal_flash_success", None)
    if flash_ok:
        st.success(flash_ok)
    flash_warn = st.session_state.pop("portal_flash_warn", None)
    if flash_warn:
        st.warning(flash_warn)

    # 若已連接過帳號，顯示本機已記憶之帳號清單與一鍵同步按鈕
    if data.accounts:
        st.markdown(
            f"""
            <div class="portal-card">
                <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:0.6rem;">
                    <span style="font-size:1.15rem; font-weight:700; color:#f8fafc;">🎮 本機已記憶的召喚師帳號</span>
                    <span class="status-badge-ok">● 已同步 {len(data.normalized_matches)} 場對戰</span>
                </div>
                <p style="color:#cbd5e1; font-size:0.9rem; margin:0;">
                    系統已自動記住您先前連接過的帳號，無需重新輸入！您可直接點擊下方同步最新對戰，或點選左側選單檢視戰績與 AI 分析。
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        for a in data.accounts:
            ac1, ac2 = st.columns([3.5, 1.5])
            with ac1:
                st.markdown(f"⚡ **{a.game_name}#{a.tag_line}** &nbsp;｜&nbsp; 伺服器：`{a.region.upper()}`")
            with ac2:
                if st.button("🔄 同步最新 10 場", key=f"home_sync_{a.account_id}", use_container_width=True):
                    if not settings.is_riot_api_configured:
                        st.error("❌ 系統尚未設定有效的 `RIOT_API_KEY`。")
                    else:
                        with st.spinner(f"📡 正在同步 {a.game_name}#{a.tag_line} 最新對戰..."):
                            try:
                                _, c = bind_and_sync_riot_account(
                                    db=db, user_id=user_id, game_name=a.game_name,
                                    tag_line=a.tag_line, platform=a.region, match_count=10,
                                )
                                if c > 0:
                                    st.session_state["portal_flash_success"] = f"✅ 同步完成！已為 `{a.game_name}#{a.tag_line}` 更新 {c} 場對戰紀錄。"
                                else:
                                    st.session_state["portal_flash_warn"] = "⚠️ 查詢成功但沒有抓到任何新對戰紀錄。"
                                st.rerun()
                            except Exception as e:
                                st.error(f"❌ 同步失敗：{type(e).__name__} - {str(e)}")

    # 登入/連接樣式表單卡片
    st.markdown(
        """
        <div class="esports-card" style="border-top: 3px solid #f59e0b; margin-bottom: 0.8rem;">
            <h3 style="margin-top:0; margin-bottom:0.4rem; color:#f8fafc;">🔗 連接您的 Riot Games 帳號</h3>
            <p style="color:#cbd5e1; font-size:0.92rem; margin-bottom:0;">
                不知道怎麼填嗎？請打開您的英雄聯盟客戶端，將滑鼠移到右上角頭像旁即可看到完整 <strong>Riot ID</strong>（格式為 <code>遊戲名稱#玩家標籤</code>）。
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with st.form("home_portal_connect_form"):
        col1, col2, col3 = st.columns([2.6, 2, 1.8])
        with col1:
            g_name = st.text_input(
                "遊戲名稱 (Game Name)",
                placeholder="例如：Faker 或 絕不投降",
                help="請填寫 # 號「前面」的遊戲名稱。",
            )
        with col2:
            t_line = st.text_input(
                "玩家標籤 (# Tagline，非伺服器)",
                placeholder="例如：0000、1234、TW2",
                help="請填寫 # 號「後面」的 3~5 碼個人標籤（不需輸入 # 號）。注意：這不是伺服器名稱，只是部分帳號預設標籤恰好為 TW2 或 KR1。",
            )
        with col3:
            plat_label = st.selectbox(
                "遊玩伺服器 (Server)",
                options=[
                    "tw2 (台港澳)",
                    "kr (韓國)",
                    "jp1 (日本)",
                    "na1 (北美)",
                    "euw1 (西歐)",
                ],
                index=0,
                help="請選擇您實際遊玩的伺服器區域，這與 # 後面的標籤無關。",
            )

        sync_cnt = st.slider("初次同步近期對戰場數", min_value=3, max_value=20, value=10)
        submitted = st.form_submit_button("⚡ 連接帳號並同步近期戰績", type="primary", use_container_width=True)

    if submitted:
        clean_name = g_name.strip()
        clean_tag = t_line.strip().lstrip("#")
        platform_code = plat_label.split(" ")[0]

        if not clean_name or not clean_tag:
            st.warning("⚠️ 請完整填寫「遊戲名稱」與「# 後面的玩家標籤」。")
        elif not settings.is_riot_api_configured:
            st.error("❌ 系統尚未設定有效的 `RIOT_API_KEY`，目前無法向 Riot 官方伺服器查詢。")
        else:
            with st.spinner(f"📡 正在連接 {clean_name}#{clean_tag} ({platform_code.upper()}) 並同步近期對戰..."):
                try:
                    acc, cnt = bind_and_sync_riot_account(
                        db=db,
                        user_id=user_id,
                        game_name=clean_name,
                        tag_line=clean_tag,
                        platform=platform_code,
                        match_count=sync_cnt,
                    )
                    if cnt > 0:
                        st.session_state["portal_flash_success"] = f"✅ 成功連接 `{acc.game_name}#{acc.tag_line}`！已為您同步 {cnt} 場比賽資料，請點選左側「📊 總覽儀表板」開始檢視。"
                    else:
                        st.session_state["portal_flash_warn"] = f"⚠️ 已成功綁定 `{acc.game_name}#{acc.tag_line}`，但未能同步到比賽資料（請確認伺服器區域是否正確，或該帳號近期是否有對戰）。"
                    st.rerun()
                except Exception as e:
                    st.error(f"❌ 連接或同步失敗：{type(e).__name__} - {str(e)}")

    # 三大核心特色簡介卡
    st.markdown("<br>", unsafe_allow_html=True)
    f1, f2, f3 = st.columns(3)
    with f1:
        st.markdown(
            """
            <div class="esports-card">
                <h4 style="color:#38bdf8; margin-top:0;">📊 客觀數據視覺化</h4>
                <p style="color:#cbd5e1; font-size:0.9rem; margin:0;">
                    直接串接 Riot 官方 Match-V5 數據，精確計算 KDA、CS/min、傷害佔比與視野指標，缺失欄位誠實標示不補 0。
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with f2:
        st.markdown(
            """
            <div class="esports-card">
                <h4 style="color:#fbbf24; margin-top:0;">🧠 AI 戰術覆盤教練</h4>
                <p style="color:#cbd5e1; font-size:0.9rem; margin:0;">
                    由 GroqCloud 大型語言模型根據真實數據產生繁體中文覆盤，明確區分數據事實、解讀與練習建議。
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with f3:
        st.markdown(
            """
            <div class="esports-card">
                <h4 style="color:#34d399; margin-top:0;">💾 專屬長期成長記憶</h4>
                <p style="color:#cbd5e1; font-size:0.9rem; margin:0;">
                    跨場次追蹤您的常用英雄、優劣勢與改善目標，並可隨時由您親自檢視與刪除記憶。
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )


# ==================== 1. Dashboard — 個人總覽 ====================

def render_dashboard_page(db: DatabaseManager, user_id: str) -> None:
    """渲染個人總覽儀表板"""
    st.markdown('<div class="hero-title">📊 個人戰績總覽 (Dashboard)</div>', unsafe_allow_html=True)
    st.markdown('<div class="hero-subtitle">即時彙整您的綁定帳號、近期對戰關鍵指標、常用英雄與最新 AI 覆盤摘要。</div>', unsafe_allow_html=True)

    data: UserDashboardData = load_user_dashboard_data(db, user_id)

    # 綁定帳號橫幅
    if data.accounts:
        acc_labels = [f"`{a.game_name}#{a.tag_line}` ({a.region.upper()})" for a in data.accounts]
        st.markdown(f"**已綁定 Riot 帳號：** {' ｜ '.join(acc_labels)}")
    else:
        st.info("ℹ️ 您尚未綁定任何 Riot Games 帳號。請前往左側「⚙️ 系統設定」綁定 Riot ID 並同步歷史對戰。")

    if not data.normalized_matches or not data.multi_stats:
        st.markdown(
            """
            <div class="esports-card" style="text-align: center; padding: 2.5rem 1.5rem;">
                <div style="font-size: 2.5rem; margin-bottom: 0.75rem;">🎮</div>
                <h3 style="color: #f8fafc; margin-bottom: 0.5rem;">尚無對戰統計資料</h3>
                <p style="color: #cbd5e1; max-width: 560px; margin: 0 auto;">
                    目前資料庫中尚無您的比賽紀錄。請先至「🏠 開始使用」或「⚙️ 系統設定」輸入 Riot ID 同步近期比賽，系統將自動為您計算客觀表現指標。
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    # 動態遊戲模式篩選器 (依據使用者實際同步之對戰自動列出各模式)
    available_queues: Dict[str, Optional[int]] = {"全部對戰模式": None}
    for m in data.normalized_matches:
        q_label = f"{m.queue_name} (Queue {m.queue_id})"
        if q_label not in available_queues:
            available_queues[q_label] = m.queue_id

    queue_choice = st.selectbox(
        "統計模式篩選：",
        options=list(available_queues.keys()),
        index=0,
        key="dashboard_queue_filter",
    )
    selected_qid = available_queues[queue_choice]
    if selected_qid is not None:
        filtered_matches = [m for m in data.normalized_matches if m.queue_id == selected_qid]
        ms = MatchCalculator.calculate_multi_match(filtered_matches, queue_filter=selected_qid)
    else:
        filtered_matches = data.normalized_matches
        ms = data.multi_stats
    if not ms.is_sample_sufficient and ms.sample_notice:
        st.warning(f"⚠️ **樣本數提示：** {ms.sample_notice}")

    # KPI 統計卡片列
    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        render_kpi_card("總比賽場次", f"{ms.total_matches} 場", f"{ms.wins} 勝 / {ms.losses} 敗", gold=True)
    with k2:
        render_kpi_card("近期勝率", f"{ms.win_rate:.1f}%", ms.queue_filtered)
    with k3:
        render_kpi_card(
            "Overall KDA",
            format_metric(ms.overall_kda, decimals=2),
            f"場均 KDA: {format_metric(ms.match_average_kda, decimals=2)}",
            gold=True,
        )
    with k4:
        render_kpi_card(
            "平均 CS / min",
            format_metric(ms.average_cs_per_minute, decimals=2),
            f"平均 CS: {format_metric(ms.average_cs, decimals=1)}",
        )
    with k5:
        render_kpi_card(
            "平均對英雄傷害",
            format_metric(ms.average_damage_to_champions, decimals=0),
            f"傷害佔比: {format_metric(ms.average_damage_share, suffix='%', decimals=1)}",
        )

    # 圖表區：勝敗分布 + 常用英雄排行
    c_left, c_right = st.columns([1, 1.4])
    with c_left:
        fig_wl = go.Figure(
            data=[
                go.Pie(
                    labels=["勝場 (Win)", "敗場 (Loss)"],
                    values=[ms.wins, ms.losses],
                    hole=0.58,
                    marker_colors=["#38bdf8", "#ef4444"],
                    textinfo="label+value",
                )
            ]
        )
        fig_wl.update_layout(**get_plotly_dark_layout("勝敗分布 (Win / Loss)"), height=320, showlegend=False)
        st.plotly_chart(fig_wl, use_container_width=True)

    with c_right:
        if ms.champion_summaries:
            top_champs = ms.champion_summaries[:6]
            fig_champ = go.Figure(
                data=[
                    go.Bar(
                        x=[c.champion_name for c in top_champs],
                        y=[c.total_matches for c in top_champs],
                        marker_color="#f59e0b",
                        text=[f"{c.win_rate:.0f}% 勝率" for c in top_champs],
                        textposition="auto",
                    )
                ]
            )
            fig_champ.update_layout(**get_plotly_dark_layout("常用英雄使用次數排行"), height=320, yaxis_title="場次")
            st.plotly_chart(fig_champ, use_container_width=True)
        else:
            st.info("尚無英雄統計資料。")

    # 主要位置表現 + 最近比賽摘要
    col_pos, col_recent = st.columns([1, 1.3])
    with col_pos:
        st.markdown("#### 🧭 主要位置表現")
        if ms.position_summaries:
            pos_rows = [
                {
                    "位置": p.position,
                    "場次": p.total_matches,
                    "勝率": f"{p.win_rate:.1f}%",
                    "Overall KDA": format_metric(p.overall_kda, decimals=2),
                    "平均視野": format_metric(p.average_vision_score, decimals=1),
                }
                for p in ms.position_summaries
            ]
            st.dataframe(pd.DataFrame(pos_rows), use_container_width=True, hide_index=True)
        else:
            st.caption("無位置分布資料。")

    with col_recent:
        st.markdown("#### 🕒 最近 5 場比賽摘要")
        recent_rows = []
        for m in data.normalized_matches[:5]:
            s = MatchCalculator.calculate_single_match(m)
            recent_rows.append(
                {
                    "日期": format_timestamp_ms(m.game_creation),
                    "英雄": m.player.champion_name,
                    "結果": "勝" if m.player.win else "敗",
                    "K/D/A": f"{format_metric(m.player.kills)}/{format_metric(m.player.deaths)}/{format_metric(m.player.assists)}",
                    "KDA": format_metric(s.kda, decimals=2),
                    "CS/min": format_metric(s.cs_per_minute, decimals=2),
                }
            )
        st.dataframe(pd.DataFrame(recent_rows), use_container_width=True, hide_index=True)

    # 最新 AI 分析摘要
    st.markdown("#### 🧠 最新 AI 分析摘要")
    if data.analyses:
        latest = data.analyses[0]
        res_dict = latest.analysis_result
        st.markdown(
            f"""
            <div class="esports-card">
                <div style="display:flex; justify-content:space-between; margin-bottom:0.4rem;">
                    <span class="status-badge-ok">{'單場覆盤' if latest.analysis_type == 'single_match' else '多場趨勢'}</span>
                    <span style="color:#64748b; font-size:0.82rem;">模型：{latest.model_name} ｜ 時間：{latest.created_at[:19]}</span>
                </div>
                <p style="color:#e2e8f0; margin-bottom:0.4rem;">{res_dict.get('summary', '無摘要')}</p>
                <p style="color:#38bdf8; font-size:0.9rem; margin:0;"><strong>總結：</strong>{res_dict.get('conclusion', '')}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.caption("尚未產生過 AI 分析報告，請前往「🧠 AI 智能分析」體驗覆盤功能。")


# ==================== 2. Match Detail — 單場比賽 ====================

def render_match_detail_page(db: DatabaseManager, user_id: str) -> None:
    """渲染單場比賽清單與詳細統計頁面"""
    st.markdown('<div class="hero-title">⚔️ 單場比賽詳情 (Match Detail)</div>', unsafe_allow_html=True)
    st.markdown('<div class="hero-subtitle">檢視每場對戰的完整指標。缺失欄位嚴格標示為「無資料」，絕不補 0。</div>', unsafe_allow_html=True)

    data = load_user_dashboard_data(db, user_id)
    if not data.normalized_matches:
        st.info("ℹ️ 目前尚無比賽紀錄，請先至「⚙️ 系統設定」綁定 Riot 帳號並同步比賽。")
        return

    # 歷史比賽清單表格
    table_rows = []
    match_options: Dict[str, NormalizedMatch] = {}
    for idx, m in enumerate(data.normalized_matches):
        s = MatchCalculator.calculate_single_match(m)
        date_str = format_timestamp_ms(m.game_creation)
        label = f"{date_str} | {m.player.champion_name} ({m.player.position}) | {'勝利' if m.player.win else '敗北'} | {m.match_id}"
        match_options[label] = m
        table_rows.append(
            {
                "比賽日期": date_str,
                "英雄": m.player.champion_name,
                "位置": m.player.position,
                "勝負": "✅ 勝" if m.player.win else "❌ 敗",
                "K/D/A": f"{format_metric(m.player.kills)}/{format_metric(m.player.deaths)}/{format_metric(m.player.assists)}",
                "KDA": format_metric(s.kda, decimals=2),
                "CS/min": format_metric(s.cs_per_minute, decimals=2),
                "對英雄傷害": format_metric(m.player.total_damage_to_champions),
                "視野分數": format_metric(m.player.vision_score),
                "遊戲時間": format_duration_minutes(m.game_duration),
                "模式": m.queue_name,
            }
        )

    st.dataframe(pd.DataFrame(table_rows), use_container_width=True, hide_index=True)

    st.divider()
    selected_label = st.selectbox("選擇要深入檢視的場次：", options=list(match_options.keys()))
    m = match_options[selected_label]
    s: MatchStatistics = MatchCalculator.calculate_single_match(m)
    p = m.player

    badge = '<span class="status-badge-ok">勝利 Victory</span>' if p.win else '<span class="status-badge-loss">敗北 Defeat</span>'
    st.markdown(
        f"### {p.champion_name} ({p.position}) &nbsp; {badge} &nbsp; "
        f"<span style='color:#94a3b8; font-size:0.9rem;'>{m.queue_name} ｜ 時長 {format_duration_minutes(m.game_duration)} ｜ {format_timestamp_ms(m.game_creation)}</span>",
        unsafe_allow_html=True,
    )

    if s.data_quality_issues:
        st.warning("⚠️ **資料品質提示：** " + "；".join(s.data_quality_issues))

    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown("#### ⚔️ 戰鬥表現")
        st.write(f"- **K / D / A：** `{format_metric(p.kills)} / {format_metric(p.deaths)} / {format_metric(p.assists)}`")
        st.write(f"- **KDA 比率：** `{format_metric(s.kda, decimals=2)}`")
        st.write(f"- **對英雄總傷害：** `{format_metric(p.total_damage_to_champions)}`")
        st.write(f"- **分均傷害 (DPM)：** `{format_metric(s.damage_per_minute, decimals=1)}`")
        st.write(f"- **團隊傷害佔比：** `{format_metric(s.damage_share, suffix='%', decimals=1)}`")
        st.write(f"- **擊殺參與率 (KP)：** `{format_metric(s.kill_participation, suffix='%', decimals=1)}`")

    with c2:
        st.markdown("#### 💰 經濟與發育")
        st.write(f"- **總吃兵數 (CS)：** `{format_metric(p.cs)}`")
        st.write(f"- **分均吃兵 (CS/min)：** `{format_metric(s.cs_per_minute, decimals=2)}`")
        st.write(f"- **獲得金錢 (Gold)：** `{format_metric(p.gold_earned)}`")
        st.write(f"- **分均經濟 (GPM)：** `{format_metric(s.gold_per_minute, decimals=1)}`")
        st.write(f"- **英雄等級：** `{format_metric(p.champ_level)}`")

    with c3:
        st.markdown("#### 👁️ 視野與對局資訊")
        st.write(f"- **視野分數：** `{format_metric(p.vision_score)}`")
        st.write(f"- **分均視野：** `{format_metric(s.vision_score_per_minute, decimals=2)}`")
        st.write(f"- **插眼數 (Placed)：** `{format_metric(p.wards_placed)}`")
        st.write(f"- **排眼數 (Killed)：** `{format_metric(p.wards_killed)}`")
        st.write(f"- **購買控制守衛：** `{format_metric(p.vision_wards_bought)}`")
        st.write(f"- **遊戲版本：** `{m.game_version or '無資料'}`")


# ==================== 3. AI Analyst — AI 分析 ====================

def render_ai_analyst_page(db: DatabaseManager, user_id: str) -> None:
    """渲染整合 Phase 4 分析與 Phase 6 長期記憶的 AI 分析頁面"""
    st.markdown('<div class="hero-title">🧠 AI 智能戰術分析 (AI Analyst)</div>', unsafe_allow_html=True)
    st.markdown('<div class="hero-subtitle">嚴格以 Python 計算之真實統計為依據，並選擇性結合您的長期記憶提供客觀繁體中文覆盤。</div>', unsafe_allow_html=True)

    if not settings.is_groq_api_configured:
        st.warning("⚠️ 尚未設定有效的 `GROQ_API_KEY`，無法執行即時 AI 分析。請於 `.env` 設定後重啟。")

    data = load_user_dashboard_data(db, user_id)
    if not data.normalized_matches:
        st.info("ℹ️ 目前尚無比賽資料可供分析。請先至「⚙️ 系統設定」綁定 Riot 帳號並同步對戰。")
        return

    # 記憶狀態提示
    if data.memory_bundle:
        st.markdown(
            f'<span class="section-tag-memory">💾 已載入玩家長期記憶</span> '
            f'（可信度：`{data.memory_bundle.profile.confidence_level}` ｜ 最後更新：`{data.memory_bundle.profile.updated_at[:19]}`）',
            unsafe_allow_html=True,
        )
    else:
        st.caption("ℹ️ 尚未建立玩家長期記憶，本次將依據單場/多場當下統計進行純粹分析。")

    mode = st.radio("選擇分析模式：", options=["單場比賽覆盤 (Single Match)", "多場綜合趨勢 (Multi-Match)"], horizontal=True)

    if mode.startswith("單場"):
        match_map = {
            f"{format_timestamp_ms(m.game_creation)} | {m.player.champion_name} ({m.player.position}) | {'勝' if m.player.win else '敗'} | {m.match_id}": m
            for m in data.normalized_matches
        }
        selected_key = st.selectbox("選擇要分析的單場比賽：", options=list(match_map.keys()))
        target_match = match_map[selected_key]
        single_stats = MatchCalculator.calculate_single_match(target_match)

        # 清楚區分 1. 本場客觀事實
        with st.expander("📌 本場比賽客觀事實 (Python 計算結果，AI 不得覆蓋)", expanded=True):
            fc1, fc2, fc3, fc4 = st.columns(4)
            fc1.metric("英雄 / 結果", f"{target_match.player.champion_name}", "勝利" if target_match.player.win else "敗北")
            fc2.metric("KDA", format_metric(single_stats.kda, decimals=2), f"{format_metric(target_match.player.kills)}/{format_metric(target_match.player.deaths)}/{format_metric(target_match.player.assists)}")
            fc3.metric("CS / min", format_metric(single_stats.cs_per_minute, decimals=2), f"總 CS: {format_metric(target_match.player.cs)}")
            fc4.metric("傷害佔比", format_metric(single_stats.damage_share, suffix="%", decimals=1), f"視野: {format_metric(target_match.player.vision_score)}")

        if st.button("🚀 產生單場 AI 戰術覆盤", type="primary", disabled=not settings.is_groq_api_configured):
            with st.spinner("🤖 正在呼叫 GroqCloud 生成繁體中文單場覆盤..."):
                try:
                    res = run_single_match_analysis_and_save(
                        db=db,
                        user_id=user_id,
                        normalized_match=target_match,
                        memory_bundle=data.memory_bundle,
                    )
                    st.session_state[f"last_single_analysis_{user_id}"] = res
                    st.success("✅ 單場 AI 覆盤完成並已保存至歷史分析紀錄！")
                except Exception as e:
                    st.error(f"❌ 單場分析失敗：{type(e).__name__} - {str(e)}")

        cached_single = st.session_state.get(f"last_single_analysis_{user_id}")
        if isinstance(cached_single, SingleMatchAnalysis):
            _render_analysis_report_card(cached_single.to_dict(), is_multi=False, memory_bundle=data.memory_bundle)

    else:
        max_n = len(data.normalized_matches)
        selected_n = st.slider("選擇要納入分析的最近場次數：", min_value=1, max_value=max_n, value=min(10, max_n))
        subset = data.normalized_matches[:selected_n]
        multi_stats = MatchCalculator.calculate_multi_match(subset, queue_filter=None)

        with st.expander("📌 多場區間客觀事實 (Python 計算結果，AI 不得覆蓋)", expanded=True):
            mc1, mc2, mc3, mc4 = st.columns(4)
            mc1.metric("樣本場次", f"{multi_stats.total_matches} 場", f"勝率 {multi_stats.win_rate:.1f}%")
            mc2.metric("Overall KDA", format_metric(multi_stats.overall_kda, decimals=2))
            mc3.metric("場均 KDA", format_metric(multi_stats.match_average_kda, decimals=2))
            mc4.metric("平均 CS/min", format_metric(multi_stats.average_cs_per_minute, decimals=2))

        if st.button("🚀 產生多場 AI 綜合分析", type="primary", disabled=not settings.is_groq_api_configured):
            with st.spinner("🤖 正在呼叫 GroqCloud 生成繁體中文多場趨勢分析..."):
                try:
                    res = run_multi_match_analysis_and_save(
                        db=db,
                        user_id=user_id,
                        normalized_matches=subset,
                        memory_bundle=data.memory_bundle,
                    )
                    st.session_state[f"last_multi_analysis_{user_id}"] = res
                    st.success("✅ 多場 AI 趨勢分析完成並已保存至歷史分析紀錄！")
                except Exception as e:
                    st.error(f"❌ 多場分析失敗：{type(e).__name__} - {str(e)}")

        cached_multi = st.session_state.get(f"last_multi_analysis_{user_id}")
        if isinstance(cached_multi, MultiMatchAnalysis):
            _render_analysis_report_card(cached_multi.to_dict(), is_multi=True, memory_bundle=data.memory_bundle)

    # 顯示已保存至資料庫的歷史 AI 分析紀錄 (Phase 5 持久化整合)
    if data.analyses:
        st.divider()
        with st.expander(f"📜 已保存的歷史 AI 分析紀錄 (共 {len(data.analyses)} 筆)", expanded=False):
            for rec in data.analyses[:10]:
                type_label = "單場覆盤" if rec.analysis_type == "single_match" else "多場趨勢"
                st.markdown(f"**[{type_label}]** `{rec.created_at[:19]}` ｜ 模型：`{rec.model_name}`")
                st.write(rec.analysis_result.get("summary", ""))
                st.caption(f"總結：{rec.analysis_result.get('conclusion', '')}")
                st.divider()


def _render_analysis_report_card(
    result: Dict[str, Any],
    is_multi: bool,
    memory_bundle: Optional[Any],
) -> None:
    """清楚區分歷史記憶與 AI 解讀建議的報告卡片"""
    if memory_bundle:
        with st.expander("💾 2. 玩家過去的歷史記憶對照 (Phase 6)", expanded=False):
            st.write(f"**可信度：** `{memory_bundle.profile.confidence_level}`")
            st.write(memory_bundle.profile.profile_summary)

    st.markdown('<span class="section-tag-fact">🤖 3. AI 戰術解讀與建議 (Phase 4)</span>', unsafe_allow_html=True)
    st.info(f"**整體摘要：** {result.get('summary', '')}")

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("##### 🌟 表現優勢 (Strengths)")
        for s in result.get("strengths", []):
            st.markdown(f"- {s}")
    with col2:
        st.markdown("##### ⚠️ 待改善項目 (Weaknesses)")
        for w in result.get("weaknesses", []):
            st.markdown(f"- {w}")

    st.markdown("##### 🔍 重要數據觀察 (Key Observations)")
    for obs in result.get("key_observations", []):
        st.markdown(f"- {obs}")

    if is_multi:
        if result.get("champion_insights"):
            st.markdown("##### 🏆 英雄池表現解析")
            for ci in result["champion_insights"]:
                st.markdown(f"- {ci}")
        if result.get("position_insights"):
            st.markdown("##### 🧭 位置影響力解析")
            for pi in result["position_insights"]:
                st.markdown(f"- {pi}")

    st.markdown("##### 💡 改善建議 (Recommendations)")
    for rec in result.get("recommendations", []):
        st.markdown(f"- {rec}")

    if result.get("data_limitations"):
        st.info("**ℹ️ 資料與分析限制：**\n" + "\n".join(f"- {lim}" for lim in result["data_limitations"]))

    st.success(f"**總結評語：** {result.get('conclusion', '')}")


# ==================== 4. Player History — 歷史表現 ====================

def render_player_history_page(db: DatabaseManager, user_id: str) -> None:
    """渲染歷史趨勢與 Plotly 視覺化頁面"""
    st.markdown('<div class="hero-title">📜 歷史表現趨勢 (Player History)</div>', unsafe_allow_html=True)
    st.markdown('<div class="hero-subtitle">追蹤跨場次的勝率累積變化、KDA 走勢、補兵效率與英雄／位置統計分布。</div>', unsafe_allow_html=True)

    data = load_user_dashboard_data(db, user_id)
    if not data.normalized_matches or not data.multi_stats:
        st.info("ℹ️ 尚無歷史比賽資料。請先至「⚙️ 系統設定」同步比賽紀錄。")
        return

    ms = data.multi_stats
    if ms.total_matches < 5:
        st.warning(f"⚠️ **樣本數不足提示：** 目前僅有 {ms.total_matches} 場比賽，趨勢圖表僅反映極短期表現波動，尚不足以判斷長期穩定趨勢。")

    # 依時間由舊到新排序繪製趨勢圖
    chronological = sorted(data.normalized_matches, key=lambda x: x.game_creation)
    labels, kdas, cs_pms, cum_win_rates = [], [], [], []
    wins_so_far = 0

    for i, m in enumerate(chronological, start=1):
        s = MatchCalculator.calculate_single_match(m)
        if m.player.win:
            wins_so_far += 1
        cum_win_rates.append(round((wins_so_far / i) * 100.0, 1))
        labels.append(f"#{i} {m.player.champion_name}")
        kdas.append(s.kda)
        cs_pms.append(s.cs_per_minute)

    # 累積勝率趨勢圖 (避免與 get_plotly_dark_layout 的 yaxis 重複傳參)
    fig_wr = go.Figure(
        data=[
            go.Scatter(
                x=labels,
                y=cum_win_rates,
                mode="lines+markers",
                line=dict(color="#f59e0b", width=3),
                name="累積勝率 (%)",
            )
        ]
    )
    fig_wr.update_layout(**get_plotly_dark_layout("累積勝率趨勢 (%)"), height=300)
    fig_wr.update_yaxes(range=[0, 105])
    st.plotly_chart(fig_wr, use_container_width=True)

    # KDA 與 CS/min 雙圖表
    c1, c2 = st.columns(2)
    with c1:
        fig_kda = go.Figure(
            data=[
                go.Scatter(
                    x=labels,
                    y=kdas,
                    mode="lines+markers",
                    line=dict(color="#38bdf8", width=2.5),
                    connectgaps=False,
                    name="單場 KDA",
                )
            ]
        )
        fig_kda.update_layout(**get_plotly_dark_layout("各場次 KDA 趨勢"), height=300)
        st.plotly_chart(fig_kda, use_container_width=True)

    with c2:
        fig_cs = go.Figure(
            data=[
                go.Scatter(
                    x=labels,
                    y=cs_pms,
                    mode="lines+markers",
                    line=dict(color="#34d399", width=2.5),
                    connectgaps=False,
                    name="CS / min",
                )
            ]
        )
        fig_cs.update_layout(**get_plotly_dark_layout("各場次 CS/min 趨勢"), height=300)
        st.plotly_chart(fig_cs, use_container_width=True)

    # 英雄與位置詳細統計表
    st.markdown("#### 🏆 常用英雄詳細統計")
    if ms.champion_summaries:
        champ_rows = [
            {
                "英雄": c.champion_name,
                "場次": c.total_matches,
                "勝/敗": f"{c.wins}W / {c.losses}L",
                "勝率": f"{c.win_rate:.1f}%",
                "Overall KDA": format_metric(c.overall_kda, decimals=2),
                "場均 KDA": format_metric(c.match_average_kda, decimals=2),
                "平均 CS/min": format_metric(c.average_cs_per_minute, decimals=2),
                "平均傷害": format_metric(c.average_damage, decimals=0),
            }
            for c in ms.champion_summaries
        ]
        st.dataframe(pd.DataFrame(champ_rows), use_container_width=True, hide_index=True)

    st.markdown("#### 🧭 不同位置表現")
    if ms.position_summaries:
        pos_rows = [
            {
                "位置": p.position,
                "場次": p.total_matches,
                "勝率": f"{p.win_rate:.1f}%",
                "Overall KDA": format_metric(p.overall_kda, decimals=2),
                "場均 KDA": format_metric(p.match_average_kda, decimals=2),
                "平均傷害": format_metric(p.average_damage, decimals=0),
                "平均視野": format_metric(p.average_vision_score, decimals=1),
            }
            for p in ms.position_summaries
        ]
        st.dataframe(pd.DataFrame(pos_rows), use_container_width=True, hide_index=True)


# ==================== 5. AI Memory — AI 長期記憶 ====================

def render_ai_memory_page_v2(db: DatabaseManager, user_id: str) -> None:
    """渲染整合 Phase 6 記憶檢視、更新、目標狀態調整與確認刪除介面"""
    st.markdown('<div class="hero-title">💾 持久化 AI 長期記憶庫 (AI Memory)</div>', unsafe_allow_html=True)
    st.markdown('<div class="hero-subtitle">檢視與管理專屬於您的長期表現記憶。所有記憶皆嚴格綁定您的應用程式身分。</div>', unsafe_allow_html=True)

    service = PlayerMemoryService(db=db)
    mem_repo = MemoryRepository(db)

    # 手動更新按鈕（絕不在頁面重新整理時自動觸發）
    col_upd, col_del = st.columns(2)
    with col_upd:
        if st.button("🔄 根據歷史對戰手動更新 AI 記憶", type="primary", use_container_width=True):
            with st.spinner("🤖 正在計算統計並整理玩家長期記憶..."):
                try:
                    service.build_or_update_memory(user_id=user_id, force_refresh=True)
                    st.success("✅ AI 長期記憶更新完成！")
                    st.rerun()
                except Exception as e:
                    st.error(f"❌ 更新記憶失敗：{type(e).__name__} - {str(e)}")

    with col_del:
        confirm_delete = st.checkbox("我已了解此操作僅刪除 AI 記憶（保留歷史對戰），並確認刪除", key="confirm_delete_memory_chk")
        if st.button("🗑️ 刪除我的 AI 長期記憶", use_container_width=True, disabled=not confirm_delete):
            deleted = service.delete_memory(user_id=user_id, acting_user_id=user_id)
            if deleted > 0:
                st.success("✅ 已永久刪除您的 AI 長期記憶，所有比賽資料與歷史分析皆完整保留。")
                st.rerun()
            else:
                st.info("ℹ️ 目前尚無可刪除的記憶資料。")

    bundle = service.get_memory(user_id=user_id)
    if not bundle:
        st.info("ℹ️ 尚未建立 AI 長期記憶。請先累積比賽資料後，點擊上方「手動更新 AI 記憶」按鈕。")
        return

    prof = bundle.profile
    perf = bundle.performance

    conf_map = {
        "confirmed": ("🟢 穩定樣本 (confirmed)", "status-badge-ok"),
        "tentative": ("🟡 初步觀察 (tentative)", "status-badge-pending"),
        "insufficient_data": ("🔴 資料不足 (insufficient_data)", "status-badge-loss"),
    }
    conf_label, conf_class = conf_map.get(prof.confidence_level, (prof.confidence_level, "status-badge-pending"))
    st.markdown(
        f'<span class="{conf_class}">{conf_label}</span> &nbsp; '
        f'<span style="color:#94a3b8; font-size:0.85rem;">最後更新時間：`{prof.updated_at[:19]}`</span>',
        unsafe_allow_html=True,
    )

    st.markdown("### 📝 長期表現摘要")
    st.info(prof.profile_summary)

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("#### 🎯 主要位置與常用英雄")
        st.write("**主要位置：**", ", ".join(prof.primary_positions) if prof.primary_positions else "無資料")
        st.write("**常用英雄：**", ", ".join(prof.frequently_played_champions) if prof.frequently_played_champions else "無資料")
        st.markdown("#### 🌟 歸納優勢")
        for s in prof.strengths or ["尚無足夠資料"]:
            st.markdown(f"- {s}")
        st.markdown("#### ⚠️ 待改善項目")
        for w in prof.weaknesses or ["尚無足夠資料"]:
            st.markdown(f"- {w}")

    with c2:
        st.markdown("#### 📊 長期統計指標 (Python 計算)")
        if perf:
            st.write(f"- **統計場次：** `{perf.total_matches}` 場 ({perf.observation_period})")
            st.write(f"- **勝率：** `{format_metric(perf.win_rate, suffix='%', decimals=1)}`")
            st.write(f"- **Overall KDA：** `{format_metric(perf.overall_kda, decimals=2)}` ｜ **場均 KDA：** `{format_metric(perf.match_average_kda, decimals=2)}`")
            st.write(f"- **平均 CS/min：** `{format_metric(perf.average_cs_per_min, decimals=2)}`")
            st.write(f"- **平均分均傷害：** `{format_metric(perf.average_damage_per_min, decimals=1)}`")
            st.write(f"- **平均視野分數：** `{format_metric(perf.average_vision_score, decimals=1)}`")

    st.markdown("### 🚀 改善目標管理 (Improvement Goals)")
    if bundle.goals:
        for g in bundle.goals:
            gc1, gc2 = st.columns([3, 1.3])
            with gc1:
                st.markdown(f"- **[{g.status.upper()}]** {g.goal_description} *(指標: `{g.related_metric or '綜合'}` | 證據場次: `{g.evidence_match_count}`)*")
            with gc2:
                new_status = st.selectbox(
                    "調整狀態",
                    options=["active", "improving", "achieved", "dismissed"],
                    index=["active", "improving", "achieved", "dismissed"].index(g.status),
                    key=f"goal_status_{g.goal_id}",
                    label_visibility="collapsed",
                )
                if new_status != g.status:
                    mem_repo.update_goal_status(
                        goal_id=g.goal_id,
                        user_id=user_id,
                        new_status=new_status,
                        user_manual_override=True,
                    )
                    st.rerun()
    else:
        st.caption("目前尚無改善目標。")

    if bundle.history:
        st.divider()
        with st.expander(f"🕒 記憶更新歷史稽核紀錄 (共 {len(bundle.history)} 筆)", expanded=False):
            for h in bundle.history:
                st.markdown(f"- `{h.created_at[:19]}` ｜ **{h.update_reason}** *(使用 {len(h.used_match_ids)} 場對戰)*")
                st.caption(f"更新後摘要：{h.new_summary}")


# ==================== 6. Settings — 設定 ====================

def render_settings_page_v2(db: DatabaseManager, user_id: str) -> None:
    """渲染系統設定、Riot 帳號綁定與資料管理頁面（嚴禁顯示敏感 API Key）"""
    st.markdown('<div class="hero-title">⚙️ 系統設定與帳號綁定 (Settings)</div>', unsafe_allow_html=True)
    st.markdown('<div class="hero-subtitle">管理您的開發階段使用者識別碼、綁定 Riot Games 帳號與檢視 LLM 模型設定。</div>', unsafe_allow_html=True)

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("#### 👤 應用程式使用者識別資訊")
        st.write(f"- **目前 User ID：** `{user_id}`")
        st.caption("⚠️ 安全性提示：目前為本機開發階段之 UUID 識別機制（並非正式帳號密碼登入系統），不同 User ID 之資料於資料庫層嚴格隔離。")

        st.markdown("#### 🤖 LLM 模型設定狀態")
        st.write(f"- **GroqCloud 狀態：** {'✅ 已設定就緒' if settings.is_groq_api_configured else '⏳ 未設定'}")
        st.write(f"- **目前使用模型：** `{settings.GROQ_MODEL}`")
        st.caption("🔒 基於安全性規範，畫面不顯示任何 API Key 或 `.env` 敏感設定。")

    with c2:
        st.markdown("#### 🔗 綁定 Riot 帳號並同步對戰")
        with st.form("settings_bind_riot_form"):
            g_name = st.text_input(
                "遊戲名稱 (Game Name)",
                placeholder="例如：Faker 或 絕不投降",
                help="請填寫 # 號「前面」的名稱。",
            )
            t_line = st.text_input(
                "玩家標籤 (# Tagline，非伺服器)",
                placeholder="例如：0000、1234、TW2",
                help="請填寫 # 號「後面」的 3~5 碼個人標籤（不需輸入 # 號）。注意：這不是伺服器名稱。",
            )
            plat_label = st.selectbox(
                "遊玩伺服器 (Server)",
                options=["tw2 (台港澳)", "kr (韓國)", "jp1 (日本)", "na1 (北美)", "euw1 (西歐)"],
                index=0,
            )
            sync_cnt = st.slider("同步最近場次數量", min_value=3, max_value=20, value=10)
            submitted = st.form_submit_button("⚡ 綁定並同步近期比賽", type="primary", use_container_width=True)

        if submitted:
            plat = plat_label.split(" ")[0]
            if not g_name.strip() or not t_line.strip():
                st.warning("⚠️ 請完整輸入遊戲名稱與標籤代碼。")
            elif not settings.is_riot_api_configured:
                st.error("❌ 尚未設定有效的 `RIOT_API_KEY`，無法向 Riot Games API 發起查詢。")
            else:
                with st.spinner("📡 正在查詢 Riot API 並同步比賽至本機資料庫..."):
                    try:
                        acc, cnt = bind_and_sync_riot_account(
                            db=db,
                            user_id=user_id,
                            game_name=g_name,
                            tag_line=t_line,
                            platform=plat,
                            match_count=sync_cnt,
                        )
                        st.success(f"✅ 成功綁定 `{acc.game_name}#{acc.tag_line}`，並同步 {cnt} 場對戰紀錄！")
                        st.rerun()
                    except Exception as e:
                        st.error(f"❌ 綁定或同步失敗：{type(e).__name__} - {str(e)}")

    st.divider()
    st.markdown("#### 📋 已綁定之 Riot 帳號清單")
    acc_repo = RiotAccountRepository(db)
    accounts = acc_repo.list_user_accounts(user_id=user_id)
    if accounts:
        for a in accounts:
            ac1, ac2 = st.columns([4, 1])
            with ac1:
                st.write(f"🎮 **{a.game_name}#{a.tag_line}** ｜ 伺服器：`{a.region.upper()}` ｜ 綁定時間：`{a.created_at[:19]}`")
            with ac2:
                if st.button("解除綁定", key=f"unbind_{a.account_id}"):
                    acc_repo.unbind_account(a.account_id, user_id=user_id)
                    st.success("已解除綁定。")
                    st.rerun()
    else:
        st.caption("目前尚未綁定任何 Riot 帳號。")
