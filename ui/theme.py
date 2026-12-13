"""
LoL AI Analyst - 電競風格深色主題與共用格式化工具 (UI Theme & Helpers)

提供：
- 深色電競風格 CSS (深海藍黑背景、海克斯科技藍與榮耀金強調色)
- 嚴格區分 0 與 None 的數值格式化函式 (None 顯示為「無資料」，絕不顯示為 0)
- 共用空狀態與 Plotly 深色圖表版型設定
"""

from datetime import datetime, timezone
from typing import Any, Dict, Optional
import streamlit as st


def inject_esports_theme_css() -> None:
    """注入高對比度、具科技質感之深色電競分析平台 CSS (Hextech Cyber-Esports Theme)"""
    st.markdown(
        """
        <style>
        /* 全域深邃科技感背景 (Hextech Obsidian + Subtle Ambient Glow) */
        .stApp {
            background-color: #060913;
            background-image:
                radial-gradient(circle at 12% 8%, rgba(14, 165, 233, 0.14), transparent 38%),
                radial-gradient(circle at 88% 85%, rgba(245, 158, 11, 0.09), transparent 38%);
            color: #f1f5f9;
        }
        section[data-testid="stSidebar"] {
            background-color: #0a0f1d;
            border-right: 1px solid rgba(56, 189, 248, 0.22);
        }
        .main .block-container {
            padding-top: 2rem;
            padding-bottom: 3.5rem;
            max-width: 1200px;
        }

        /* 全面提升文字對比度，並確保所有原生元件皆為深色底亮字 */
        .stApp p, .stApp li, .stApp label,
        div[data-testid="stMarkdownContainer"] p,
        div[data-testid="stMarkdownContainer"] li,
        div[data-testid="stWidgetLabel"] label,
        div[data-testid="stWidgetLabel"] p {
            color: #f1f5f9;
        }
        div[data-testid="stCaptionContainer"], .stCaption {
            color: #cbd5e1 !important;
            font-size: 0.88rem !important;
        }
        h1, h2, h3, h4, h5 {
            color: #f8fafc !important;
            letter-spacing: -0.01em;
        }
        div[data-testid="stMetricValue"] {
            color: #f8fafc !important;
            font-weight: 700 !important;
        }
        div[data-testid="stMetricLabel"] p {
            color: #cbd5e1 !important;
            font-weight: 600 !important;
        }
        div[data-testid="stMetricDelta"] {
            color: #38bdf8 !important;
        }

        /* 表單、展開區塊與提示框強制深色高對比，杜絕淺色底配白字 */
        div[data-testid="stForm"] {
            background: rgba(15, 23, 42, 0.88) !important;
            border: 1px solid rgba(56, 189, 248, 0.28) !important;
            border-radius: 12px !important;
            padding: 1.25rem !important;
        }
        div[data-testid="stExpander"] {
            background-color: #0f172a !important;
            border: 1px solid #334155 !important;
            border-radius: 10px !important;
        }
        div[data-testid="stExpander"] summary,
        div[data-testid="stExpander"] summary p {
            color: #f8fafc !important;
            background-color: #0f172a !important;
        }
        div[data-testid="stAlert"] {
            background-color: rgba(15, 23, 42, 0.92) !important;
            color: #f8fafc !important;
            border: 1px solid #334155 !important;
        }
        div[data-testid="stAlert"] p {
            color: #f8fafc !important;
        }

        /* 下拉選單 Popover 強制深底白字 */
        div[data-baseweb="popover"],
        ul[role="listbox"],
        li[role="option"] {
            background-color: #0f172a !important;
            color: #f8fafc !important;
        }
        li[role="option"]:hover {
            background-color: #1e293b !important;
        }

        /* 次要按鈕 (Secondary Button) 強制深底亮字 */
        button[kind="secondary"] {
            background-color: #1e293b !important;
            color: #f8fafc !important;
            border: 1px solid #475569 !important;
            border-radius: 8px !important;
        }
        button[kind="secondary"]:hover {
            background-color: #334155 !important;
            border-color: #38bdf8 !important;
        }

        /* 品牌科技感漸層標題 */
        .hero-title {
            font-size: 2.35rem;
            font-weight: 800;
            background: linear-gradient(90deg, #38bdf8 0%, #818cf8 45%, #fbbf24 100%);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            margin-bottom: 0.35rem;
            letter-spacing: -0.02em;
        }
        .hero-subtitle {
            font-size: 1.08rem;
            color: #cbd5e1;
            margin-bottom: 1.6rem;
            line-height: 1.65;
        }

        /* 玻璃擬態科技感卡片 */
        .esports-card, .custom-card {
            background: rgba(15, 23, 42, 0.78);
            backdrop-filter: blur(12px);
            border: 1px solid rgba(56, 189, 248, 0.22);
            border-radius: 12px;
            padding: 1.35rem;
            margin-bottom: 1rem;
            box-shadow: 0 8px 24px rgba(0, 0, 0, 0.4);
        }
        .portal-card {
            background: linear-gradient(160deg, rgba(15, 23, 42, 0.92), rgba(10, 15, 29, 0.96));
            border: 1px solid rgba(56, 189, 248, 0.35);
            border-top: 3px solid #38bdf8;
            border-radius: 14px;
            padding: 1.6rem 1.8rem;
            margin-bottom: 1.4rem;
            box-shadow: 0 12px 32px rgba(2, 132, 199, 0.16);
        }
        .kpi-card {
            background: linear-gradient(145deg, rgba(17, 24, 39, 0.95), rgba(15, 23, 42, 0.9));
            border: 1px solid rgba(56, 189, 248, 0.25);
            border-top: 3px solid #38bdf8;
            border-radius: 12px;
            padding: 1.05rem 1.2rem;
            margin-bottom: 0.75rem;
            box-shadow: 0 4px 16px rgba(0, 0, 0, 0.35);
        }
        .kpi-card-gold {
            border-color: rgba(245, 158, 11, 0.3);
            border-top-color: #f59e0b;
        }
        .kpi-label {
            font-size: 0.84rem;
            color: #cbd5e1;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            margin-bottom: 0.3rem;
        }
        .kpi-value {
            font-size: 1.7rem;
            font-weight: 800;
            color: #ffffff;
        }
        .kpi-sub {
            font-size: 0.82rem;
            color: #94a3b8;
            margin-top: 0.25rem;
        }

        /* 輸入框與下拉選單高對比樣式 */
        div[data-baseweb="input"] > div,
        div[data-baseweb="select"] > div {
            background-color: #0f172a !important;
            border: 1px solid #334155 !important;
            color: #f8fafc !important;
            border-radius: 8px !important;
        }
        div[data-baseweb="input"] input {
            color: #f8fafc !important;
            -webkit-text-fill-color: #f8fafc !important;
        }
        div[data-baseweb="input"] input::placeholder {
            color: #94a3b8 !important;
            -webkit-text-fill-color: #94a3b8 !important;
        }

        /* 按鈕科技感漸層 */
        button[kind="primary"] {
            background: linear-gradient(135deg, #0284c7, #06b6d4) !important;
            border: 1px solid rgba(56, 189, 248, 0.5) !important;
            color: #ffffff !important;
            font-weight: 700 !important;
            border-radius: 8px !important;
            box-shadow: 0 4px 14px rgba(14, 165, 233, 0.35) !important;
        }
        button[kind="primary"]:hover {
            box-shadow: 0 6px 20px rgba(56, 189, 248, 0.55) !important;
        }

        /* 狀態徽章 */
        .status-badge-ok {
            background-color: rgba(16, 185, 129, 0.2);
            color: #6ee7b7;
            border: 1px solid rgba(16, 185, 129, 0.45);
            padding: 0.22rem 0.65rem;
            border-radius: 9999px;
            font-size: 0.8rem;
            font-weight: 600;
        }
        .status-badge-pending {
            background-color: rgba(245, 158, 11, 0.2);
            color: #fcd34d;
            border: 1px solid rgba(245, 158, 11, 0.45);
            padding: 0.22rem 0.65rem;
            border-radius: 9999px;
            font-size: 0.8rem;
            font-weight: 600;
        }
        .status-badge-loss {
            background-color: rgba(239, 68, 68, 0.2);
            color: #fca5a5;
            border: 1px solid rgba(239, 68, 68, 0.45);
            padding: 0.22rem 0.65rem;
            border-radius: 9999px;
            font-size: 0.8rem;
            font-weight: 600;
        }

        /* 分區標示 */
        .section-tag-fact {
            color: #38bdf8;
            font-weight: 700;
            font-size: 0.95rem;
        }
        .section-tag-memory {
            color: #fbbf24;
            font-weight: 700;
            font-size: 0.95rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def format_metric(
    value: Optional[Any],
    suffix: str = "",
    decimals: Optional[int] = None,
    missing_label: str = "無資料",
) -> str:
    """
    安全格式化統計數值：
    - 若為 None，嚴格回傳 '無資料'（絕不顯示為 0）
    - 若為真實 0，正常顯示 '0' 或 '0.0'
    """
    if value is None:
        return missing_label
    if isinstance(value, float) and decimals is not None:
        return f"{value:.{decimals}f}{suffix}"
    return f"{value}{suffix}"


def format_duration_minutes(seconds: float) -> str:
    """將遊戲秒數格式化為 分:秒"""
    total_sec = max(0, int(seconds))
    mins = total_sec // 60
    secs = total_sec % 60
    return f"{mins}分 {secs:02d}秒"


def format_timestamp_ms(timestamp_ms: int) -> str:
    """將 Riot API 毫秒時間戳記轉為本地可讀日期時間"""
    if not timestamp_ms or timestamp_ms <= 0:
        return "無資料"
    dt = datetime.fromtimestamp(timestamp_ms / 1000.0, tz=timezone.utc).astimezone()
    return dt.strftime("%Y-%m-%d %H:%M")


def get_plotly_dark_layout(title: str = "") -> Dict[str, Any]:
    """統一 Plotly 深色電競圖表樣式"""
    return {
        "title": {"text": title, "font": {"color": "#f8fafc", "size": 15}},
        "paper_bgcolor": "rgba(17, 24, 39, 0.0)",
        "plot_bgcolor": "rgba(17, 24, 39, 0.5)",
        "font": {"color": "#cbd5e1"},
        "xaxis": {"gridcolor": "#1e293b", "zerolinecolor": "#334155"},
        "yaxis": {"gridcolor": "#1e293b", "zerolinecolor": "#334155"},
        "margin": {"l": 40, "r": 20, "t": 45, "b": 40},
        "legend": {"bgcolor": "rgba(0,0,0,0)"},
    }


def render_kpi_card(label: str, value: str, sub: str = "", gold: bool = False) -> None:
    """渲染單一 KPI 卡片"""
    card_cls = "kpi-card kpi-card-gold" if gold else "kpi-card"
    st.markdown(
        f"""
        <div class="{card_cls}">
            <div class="kpi-label">{label}</div>
            <div class="kpi-value">{value}</div>
            <div class="kpi-sub">{sub}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
