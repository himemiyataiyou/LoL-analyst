# 🎮 LoL AI Analyst - 英雄聯盟戰績分析與 AI 反思平台

[![Python](https://img.shields.io/badge/Python-3.10%20%7C%203.11%20%7C%203.12-blue.svg)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.35%2B-red.svg)](https://streamlit.io/)
[![License](https://img.shields.io/badge/Status-Phase%201%20Initialized-green.svg)]()

## 📖 一、專案簡介

**LoL AI Analyst** 是一個專為英雄聯盟（League of Legends）玩家打造的對戰數據分析與 AI 輔助反思平台。

本專案的核心理念是：**以客觀數據為依據，以生成式 AI 輔助思考，而非憑空捏造或做無根據的勝率預測**。

- 📡 **官方數據源**：透過 Riot Games API 取得精確的歷史對戰資料（Account-V1、Match-V5）。
- 🧮 **Python 統計核心**：由 Python 獨立進行資料清洗、正規化與多維度指標計算（單場與多場趨勢）。
- 🧠 **GroqCloud 智能分析**：將結構化數據傳遞予大型語言模型（LLM），生成自然流暢的繁體中文戰術反思與成長建議。
- 💾 **持久化 AI 記憶**：首創玩家專屬長期記憶庫，跨越場次記錄玩家習慣與改進軌跡，實現真正具備連貫性的教練體驗。

---

## 🚀 二、目前開發進度

本專案遵循分階段（Phase）迭代開發原則：

| 階段 | 名稱 | 狀態 | 核心說明 |
| :--- | :--- | :---: | :--- |
| **Phase 1** | **專案初始化與基礎架構** | ✅ **已完成** | 建立模組化目錄結構、依賴管理、環境變數與設定管理、標準日誌、Streamlit 基礎首頁 |
| **Phase 2** | **Riot Games API 串接** | ✅ **已完成** | 實作 Account-V1、Match-V5、獨立 Regional Routing、Retry-After、退避重試與記憶體快取 |
| **Phase 3** | **數據清洗、正規化與重要特徵提取** | ✅ **已完成** | 嚴格區分真實 0 與 None、CS 缺失防禦、KDA 雙重定義、佇列篩選與有效樣本統計 (88% 覆蓋率) |
| **Phase 4** | **GroqCloud LLM 串接與戰術分析** | ✅ **已完成** | 實作 GroqClient、Prompt 結構約束、單場覆盤與多場綜合分析 (88% 測試覆蓋率) |
| **Phase 5** | **資料庫與使用者系統** | ✅ **已完成** | SQLite 資料庫初始化、5 張關聯資料表、使用者身分與 Riot ID 分離、嚴格多用戶資料隔離 |
| **Phase 6** | **AI 長期記憶系統** | ✅ **已完成** | 4 張記憶資料表、Python 統計與可信度分級、去重更新、目標追蹤與用戶自主查看/刪除 |
| **Phase 7** | **前端 UI/UX 完整實作** | ✅ **已完成** | 深色電競風格六大頁面、Plotly 趨勢視覺化、記憶與目標互動管理、缺失值防呆顯示 |
| **Phase 8** | **整合測試、安全性與部署** | ✅ **已完成 (待決策部署)** | 端到端整合測試、跨用戶隔離與日誌遮蔽審查、部署準備評估（尚未實際對外公開部署） |

---

## 📁 三、專案目錄結構

```text
LoL-AI-Analysis/
│
├── app.py                     # Streamlit 應用程式進入點與頁面路由
├── requirements.txt           # 專案 Python 依賴套件清單
├── .env.example               # 環境變數範本檔（包含說明）
├── .env                       # 本機環境變數（需自範本複製，不納入 Git）
├── .gitignore                 # Git 版本控制忽略清單
├── README.md                  # 專案說明與啟動指南（繁體中文）
├── AGENTS.md                  # AI 協同開發規範與核心決策
├── LoL_AI_Analyst_Project_Specification.md # 專案需求與規格書
│
├── config/                    # 設定管理模組
│   ├── __init__.py
│   └── settings.py            # 全域設定類別、環境變數載入與金鑰遮蔽機制
│
├── api/                       # Riot Games API 串接模組（Phase 2）
│   ├── __init__.py
│   ├── base_client.py         # HTTP 基礎客戶端 (X-Riot-Token, Timeout, 429 Retry-After, 退避重試)
│   ├── account_v1.py          # Account-V1 專用客戶端 (Riot ID -> PUUID, asia 路由)
│   ├── match_v5.py            # Match-V5 專用客戶端 (比賽清單與詳情, sea/asia 獨立路由)
│   ├── cache.py               # 線程安全比賽資料記憶體快取 (MatchCache)
│   └── exceptions.py          # 自訂例外類別 (401, 403, 404, 429, 5xx)
│
├── analysis/                  # 數據清洗、正規化與 Python 統計計算（Phase 3）
│   ├── __init__.py
│   ├── models.py              # 資料模型 (NormalizedMatch, MatchStatistics, MultiMatchStatistics)
│   ├── normalizer.py          # MatchNormalizer 原始資料清洗與玩家定位
│   ├── filters.py             # 佇列篩選 (Ranked Solo/Duo Queue 420 隔離)
│   ├── calculator.py          # MatchCalculator 單場與多場統計運算器
│   └── exceptions.py          # 分析模組專屬例外 (InvalidMatchData, ParticipantNotFound)
│
├── llm/                       # GroqCloud 整合與戰術分析模組（Phase 4）
│   ├── __init__.py
│   ├── exceptions.py          # LLM 與 Groq API 專屬自訂例外
│   ├── groq_client.py         # GroqClient (HTTP 通訊、超時退避、429 重試、金鑰脫敏)
│   ├── prompts.py             # System Prompt、單場覆盤與多場趨勢 Prompt 建構器
│   ├── analyzer.py            # LoLMatchAnalyzer (結構化 JSON 萃取與高階分析協調)
│   └── schemas.py             # SingleMatchAnalysis, MultiMatchAnalysis 輸出驗證模型
│
├── database/                  # 資料庫連線、資料模型與存取層（Phase 5）
│   ├── __init__.py
│   ├── exceptions.py          # 資料庫例外 (RecordNotFound, DuplicateRecord, UnauthorizedAccess)
│   ├── connection.py          # SQLite 連線管理、PRAGMA foreign_keys 與 Schema 初始化
│   ├── models.py              # 資料表實體模型 (UserRecord, RiotAccountRecord, UserMatchRecord 等)
│   └── repositories.py        # User / RiotAccount / Match / Analysis 四大隔離存取器
│
├── memory/                    # 持久化 AI 記憶庫（Phase 6）
│   ├── __init__.py
│   ├── exceptions.py          # 記憶專屬例外 (MemoryNotFound, GoalNotFound, MemoryUpdateError)
│   ├── models.py              # PlayerMemoryProfile, PerformanceMemory, ImprovementGoal, MemoryUpdateHistory
│   ├── repository.py          # MemoryRepository (嚴格 user_id 隔離與安全刪除機制)
│   └── service.py             # PlayerMemoryService (Python 統計與可信度分級 + Groq 文字歸納)
│
├── ui/                        # 前端 UI/UX 模組（Phase 7）
│   ├── __init__.py
│   ├── theme.py               # 深色電競主題 CSS、KPI 卡片與 None->無資料 格式化工具
│   ├── services.py            # UI 業務協調層 (帳號同步、資料載入、分析保存)
│   ├── pages.py               # 六大主要頁面 (Dashboard, Match Detail, AI Analyst, History, Memory, Settings)
│   └── components.py          # 側邊欄導覽與共用 UI 元件庫
│
└── utils/                     # 共用工具庫
    ├── __init__.py
    └── logger.py              # 標準日誌設定與敏感資訊過濾器
```

---

## 🛠️ 四、環境準備與建置方式

建議使用的 Python 版本為 **Python 3.10 至 3.12**。

### 1. 複製專案庫

```bash
git clone <repository-url>
cd LoL-AI-Analysis
```

### 2. 建立 Python 虛擬環境

建議使用專屬的虛擬環境進行開發，以避免套件衝突：

**Windows (PowerShell):**
```powershell
python -m venv .venv
```
> 若系統有多個 Python 版本或未加入 PATH，請使用 Python 3.10~3.12 的完整路徑執行 `-m venv .venv`。

### 3. 啟用虛擬環境

**Windows (PowerShell):**
```powershell
.venv\Scripts\Activate.ps1
```
*(若遇到腳本執行原則受限，可先執行 `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser`)*

**Windows (CMD):**
```cmd
.venv\Scripts\activate.bat
```

**Linux / macOS:**
```bash
source .venv/bin/activate
```

---

## 📦 五、套件安裝

啟用虛擬環境後，使用 `pip` 安裝必要依賴套件：

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### 核心套件說明
- **streamlit**：前端 Web 互動介面。
- **pandas & numpy**：數據結構化與統計指標計算。
- **plotly**：互動式數據圖表視覺化。
- **requests**：HTTP 網路請求客戶端（用於後續 Riot API 呼叫）。
- **python-dotenv**：環境變數管理。

---

## ⚙️ 六、環境變數設定 (`.env`)

本專案採用環境變數管理 API 金鑰與敏感設定。

1. 複製環境變數範例檔：
   ```powershell
   copy .env.example .env
   ```
   *(Linux / macOS 請使用 `cp .env.example .env`)*

2. 使用文字編輯器開啟 `.env`，填寫您的設定（**在 Phase 1 即使不填寫任何 API 金鑰，專案亦可正常啟動與運作**）：
   ```ini
   APP_ENV=development
   DEBUG=True

   # Riot Games API Key (Phase 2 將開始使用)
   # 取得網址：https://developer.riotgames.com/
   RIOT_API_KEY=RGAPI-your-key-here

   # 預設查詢區域
   RIOT_DEFAULT_PLATFORM=tw2
   RIOT_DEFAULT_REGION=asia

   # GroqCloud API Key (Phase 6 將開始使用)
   # 取得網址：https://console.groq.com/
   GROQ_API_KEY=gsk_your-key-here
   GROQ_MODEL=llama-3.3-70b-versatile
   ```

> ⚠️ **注意**：`.env` 已納入 `.gitignore`，請絕對不要將含有真實 API Key 的檔案提交至版本控制系統。

---

## ▶️ 七、啟動應用程式

在啟用虛擬環境的狀態下，執行以下指令啟動 Streamlit 服務：

```powershell
streamlit run app.py
```
或使用 Python 模組方式啟動：
```powershell
python -m streamlit run app.py
```

啟動後，瀏覽器將自動開啟或請手動造訪：
- **本機網址 (Local URL)**: [http://localhost:8501](http://localhost:8501)

---

## 🧠 八、Phase 4 — GroqCloud LLM 智能戰術分析架構

本階段完成了大型語言模型整合層，實現**客觀、有憑有據、繁體中文**的專業電競覆盤體驗：

### 1. 核心設計原則
- **數據事實唯一依據**：嚴禁模型憑空捏造未提供的數值，所有勝率、KDA、CS/min、傷害佔比皆嚴格採用 Phase 3 Python 計算結果。
- **嚴格區分 0 與 null (缺失)**：真實 0 代表發生 0 次；null 代表資料缺失，模型不可腦補為 0 亦不可給予負面推論。
- **KDA 雙重指標區隔**：清楚區分 `overall_kda`（累積總貢獻）與 `match_average_kda`（每場發揮水準）。
- **結構化輸出驗證**：強制啟用 Groq JSON 模式並搭配 `SingleMatchAnalysis` 與 `MultiMatchAnalysis` Schema 進行雙重驗證。

### 2. 模組架構
- `llm.groq_client.GroqClient`：統一 HTTP 客戶端，支援超時控制、HTTP 429 `Retry-After` 退避與 5xx 指數退避重試，日誌自動脫敏。
- `llm.prompts`：嚴格約束的 System Prompt、單場比賽覆盤 Prompt 與多場綜合趨勢 Prompt 建構器。
- `llm.schemas`：強韌的資料轉換模型，包含 `summary`、`strengths`、`weaknesses`、`key_observations`、`recommendations`、`data_limitations` 與 `conclusion`。
- `llm.analyzer.LoLMatchAnalyzer`：高階協調器，接收 Phase 3 的 `NormalizedMatch` 或 `MultiMatchStatistics`，一鍵完成分析與 Schema 產出。

---

## 🧪 九、測試執行指南

### 1. 執行單元測試套件 (Mock 測試，不消耗 API 額度)
```powershell
# 執行 Phase 4 單元測試 (24 項測試)
python -m unittest discover -s tests -p "test_phase4_llm.py" -v

# 執行 Phase 5 資料庫與隔離測試 (使用暫存 SQLite)
python -m unittest discover -s tests -p "test_phase5_database.py" -v

# 執行 Phase 6 AI 長期記憶測試 (使用暫存 SQLite 與 Mock LLM)
python -m unittest discover -s tests -p "test_phase6_memory.py" -v

# 執行 Phase 7 UI/UX 整合測試 (使用暫存 SQLite 與 Mock API/LLM)
python -m unittest discover -s tests -p "test_phase7_ui.py" -v

# 執行 Phase 8 端到端整合與安全測試 (使用暫存 SQLite 與 Mock API/LLM)
python -m unittest discover -s tests -p "test_phase8_integration.py" -v

# 執行全專案單元測試 (包含 Phase 2~8)
python -m unittest discover -s tests -p "test_*.py" -v
```

### 2. 執行獨立真實 Groq API 測試 (需連網與真實 API Key)
本測試為獨立腳本，不包含在預設自動化測試中：
```powershell
python tests/test_real_groq.py
```

---

## 🗄️ 十、Phase 5 — SQLite 資料庫與使用者系統架構

### 1. 資料表設計與關聯
系統採用 Python 內建 `sqlite3` 搭配強制外鍵約束（`PRAGMA foreign_keys = ON`）與交易回滾控制，共建立 5 張核心資料表：
- **`users`**：保存應用程式使用者身分（`user_id`, `display_name`, `created_at`, `updated_at`）。
- **`riot_accounts`**：保存使用者綁定的 Riot 帳號（`account_id`, `user_id` FK, `puuid`, `game_name`, `tag_line`, `region`），設有 `UNIQUE(user_id, puuid)` 約束。
- **`matches`**：共用比賽原始資料表（`match_id` PK, `raw_data` JSON），**同一場比賽只保存一份，不因多位使用者查詢而重複寫入**。
- **`user_match_records`**：關聯 `user_id`、`account_id` 與 `match_id`，保存個人視角之 Phase 3 `NormalizedMatch` JSON 與摘要數據，設有 `UNIQUE(user_id, account_id, match_id)`。
- **`ai_analyses`**：保存 Phase 4 產生的單場或多場 AI 分析結果（`analysis_id`, `user_id` FK, `account_id`, `match_id`, `analysis_type`, `analysis_result` JSON, `model_name`）。

### 2. 使用者識別與資料隔離機制
- **身分分離原則**：**Riot ID 不等於應用程式使用者身分**。Riot ID 僅作為遊戲帳號綁定，應用程式以獨立 UUID (`usr_...`) 識別使用者。
- **資料庫層級隔離**：所有 Repository 方法（如 `list_user_accounts`、`get_account`、`list_user_matches`、`get_analysis`）皆強制要求傳入 `user_id`；跨使用者存取或修改將立即於後端拋出 `UnauthorizedAccessError`，不依賴前端隱藏。
- **初始化方式**：呼叫 `DatabaseManager().initialize_schema()` 即可自動建立（或讀取 `settings.DATABASE_URL`）。

### 3. 目前安全性限制
- 本階段尚未實作正式的密碼雜湊登入、JWT 或 OAuth2 身分驗證機制；目前採用本機開發階段之 `user_id` 識別機制，未來於正式上線階段（Phase 8）需搭配完整登入驗證系統。

---

## 🧠 十一、Phase 6 — 持久化 AI 長期記憶架構

### 1. 記憶資料表設計
於 SQLite 新增 4 張與 `user_id` 嚴格綁定的記憶資料表：
- **`player_memory_profiles`**：玩家長期表現摘要、實際出場英雄與位置、優勢/弱點與已處理比賽清單（`processed_match_ids`）。
- **`performance_memories`**：長期統計特徵（勝率、Overall/Match Avg KDA、CS/min、分均傷害、視野與有效樣本數，缺失欄位保留 `NULL`）。
- **`improvement_goals`**：可追蹤的改善目標（`active`、`improving`、`achieved`、`dismissed`），內建防呆禁止僅憑 `< 3` 場比賽自動標記 `achieved`。
- **`memory_update_history`**：記錄每次更新時間、原因、引用場次與更新前後摘要，便於追溯除錯。

### 2. Python 與 LLM 職責分工與可信度控制
- **Python 負責**：讀取隔離對戰紀錄、依 `match_id` 去重、呼叫 `MatchCalculator` 計算統計、鎖定實際出現的英雄與位置，並嚴格決定可信度分級：
  - `insufficient_data`（`< 3` 場） / `tentative`（`3~7` 場） / `confirmed`（`>= 8` 場）。
- **Groq LLM 負責**：根據 Python 統計結果與先前記憶摘要，歸納繁體中文摘要、優勢與改善建議。
- **Phase 4 整合**：`LoLMatchAnalyzer` 支援可選傳入 `memory_context`，明確區分「本場事實」與「歷史記憶」；無記憶時完全維持原有分析行為。
- **使用者管理**：使用者可於 Streamlit「💾 AI 記憶庫」頁面查看記憶、手動更新或一鍵刪除記憶（刪除時僅清除記憶表，絕不誤刪歷史對戰與分析紀錄）。

---

## 🎨 十二、Phase 7 — 電競風格 UI/UX 與六大核心頁面

### 1. 六大主要頁面與資料來源
| 頁面名稱 | 核心功能 | 後端資料來源 |
| :--- | :--- | :--- |
| **📊 總覽儀表板 (Dashboard)** | 綁定帳號摘要、KPI 卡片、勝敗分布圓餅圖、常用英雄排行、近期表現與最新 AI 摘要 | `RiotAccountRepository`、`MatchCalculator`、`AnalysisRepository` |
| **⚔️ 單場比賽詳情 (Match Detail)** | 歷史比賽清單、單場戰鬥／經濟／視野指標明細（缺失嚴格顯示「無資料」） | `MatchRepository`、`MatchCalculator` |
| **🧠 AI 智能分析 (AI Analyst)** | 單場覆盤與多場綜合趨勢分析；明確區分「本場事實」、「歷史記憶」與「AI 建議」 | `LoLMatchAnalyzer`、`PlayerMemoryService`、`AnalysisRepository` |
| **📜 歷史表現趨勢 (Player History)** | Plotly 深色累積勝率、KDA、CS/min 趨勢折線圖與英雄／位置分布表 | `MatchRepository`、`MatchCalculator` |
| **💾 AI 長期記憶庫 (AI Memory)** | 檢視摘要與可信度分級、調整改善目標狀態、手動更新記憶與確認刪除（保留比賽紀錄） | `PlayerMemoryService`、`MemoryRepository` |
| **⚙️ 系統設定 (Settings)** | 查看開發階段 `user_id`、綁定 Riot ID 並同步對戰、檢視 LLM 模型設定（不顯示 API Key） | `LocalUserSessionManager`、`AccountV1Client`、`MatchV5Client` |

### 2. 操作流程
1. 啟動後至 **⚙️ 系統設定** 輸入 Riot ID 綁定並同步近期對戰。
2. 於 **📊 總覽儀表板** 與 **📜 歷史表現趨勢** 檢視統計圖表；至 **⚔️ 單場比賽詳情** 檢查單場細節。
3. 前往 **💾 AI 長期記憶庫** 手動建立／更新玩家長期記憶，再於 **🧠 AI 智能分析** 執行結合記憶的深度覆盤。

### 3. 已知限制
- 目前使用者身分採用本機開發階段之 UUID 識別，正式多用戶密碼／OAuth 登入將於 Phase 8 補齊。

---

## ✅ 十三、專案階段驗收確認狀態

- [x] **Phase 1**：專案初始化、虛擬環境、設定模組、日誌敏感資訊過濾、Streamlit 首頁骨幹。
- [x] **Phase 2**：Riot Games API 串接（Account-V1、Match-V5、獨立區域路由、429 重試、快取、8 項真實連線全數通過）。
- [x] **Phase 3**：數據清洗、正規化、Ranked Solo/Duo 佇列篩選、KDA 雙定義、有效樣本數字典、88% 測試覆蓋率。
- [x] **Phase 4**：GroqCloud LLM 串接、Prompt 結構約束、單場與多場綜合覆盤、88% 測試覆蓋率、真實 API 測試通過。
- [x] **Phase 5**：SQLite 資料庫、5 張關聯資料表、共用 Match 去重保存、嚴格多用戶資料隔離與交易回滾保護。
- [x] **Phase 6**：持久化 AI 長期記憶系統（4 張記憶表、Python 統計與可信度分級、去重更新、目標追蹤與 92% 測試覆蓋率）。
- [x] **Phase 7**：深色電競風格 UI/UX、六大完整頁面、Plotly 趨勢圖表與完整資料隔離整合。
- [x] **Phase 8 (驗證與評估)**：端到端整合測試、日誌參數脫敏與隔離審查、部署準備評估（實際公開部署與 PostgreSQL 遷移待專案負責人確認後執行）。
- [ ] **Phase 7**：前端 UI/UX 完整實作（儀表板、單場詳情、歷史趨勢圖表、Plotly 視覺化）。
- [ ] **Phase 8**：整合測試、安全性與正式部署。
