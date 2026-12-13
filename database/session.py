"""
LoL AI Analyst - 開發階段本機使用者識別與 Session 輔助模組 (Local Session Manager)

責任與邊界說明：
1. 產生與解析應用程式層級之 user_id (與 Riot ID 嚴格分離)。
2. 支援在無正式登入系統前，透過持久化的 user_id (例如 Streamlit session_state / query_params)
   於頁面重新整理或重新開啟時找回同一筆使用者資料。
3. 【重要安全性限制】：
   本模組僅為 Phase 5 開發階段之身分識別機制，並非正式身分驗證 (Authentication)。
   在尚未實作密碼雜湊、JWT 或 OAuth2 登入前，若使用者取得其他人的 user_id 並手動傳入，
   系統尚無法驗證其真實持有權。正式上線前 (Phase 8) 必須替換為經簽章驗證之登入憑證。
"""

import json
import re
from pathlib import Path
from typing import Optional
from database.exceptions import RecordNotFoundError
from database.models import UserRecord
from database.repositories import UserRepository
from utils.logger import get_logger

logger = get_logger(__name__)

_VALID_USER_ID_PATTERN = re.compile(r"^usr_[0-9a-fA-F]{12,32}$")


def load_local_user_id(state_file: Path) -> Optional[str]:
    """從本機開發暫存檔讀取上次使用的 user_id（僅供本機開發方便，不作為正式登入驗證）"""
    try:
        if not state_file.exists():
            return None
        data = json.loads(state_file.read_text(encoding="utf-8"))
        uid = data.get("last_user_id")
        if isinstance(uid, str) and _VALID_USER_ID_PATTERN.match(uid.strip()):
            return uid.strip()
    except Exception as e:
        logger.warning("讀取本機 Session 檔案失敗，將略過: %s", str(e))
    return None


def save_local_user_id(user_id: str, state_file: Path) -> None:
    """將本次本機開發使用的 user_id 寫入本機暫存檔，避免重開瀏覽器後需重新綁定帳號"""
    if not _VALID_USER_ID_PATTERN.match(user_id.strip()):
        return
    try:
        state_file.parent.mkdir(parents=True, exist_ok=True)
        state_file.write_text(
            json.dumps({"last_user_id": user_id.strip()}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception as e:
        logger.warning("寫入本機 Session 檔案失敗: %s", str(e))


class LocalUserSessionManager:
    """開發階段之應用程式使用者識別管理器"""

    def __init__(self, user_repo: UserRepository):
        self.user_repo = user_repo

    def resolve_or_create_user(
        self,
        persisted_user_id: Optional[str] = None,
        default_display_name: str = "本機召喚師",
    ) -> UserRecord:
        """
        根據持久化保存的 user_id 還原使用者身分；若不存在或未提供，則建立新的 UUIDv4 使用者。

        Args:
            persisted_user_id: 從前端 Session / URL 參數或本機設定讀取的 user_id
            default_display_name: 建立新使用者時的預設顯示名稱

        Returns:
            UserRecord: 對應之資料庫使用者紀錄
        """
        if persisted_user_id and persisted_user_id.strip():
            clean_uid = persisted_user_id.strip()
            if not _VALID_USER_ID_PATTERN.match(clean_uid):
                logger.warning("忽略格式不合法的 persisted_user_id，將建立全新使用者身分。")
            else:
                try:
                    user = self.user_repo.get_user(clean_uid)
                    return user
                except RecordNotFoundError:
                    logger.warning(
                        "找不到持久化之 user_id (%s)，將建立全新應用程式使用者身分。",
                        clean_uid,
                    )

        # 建立全新高熵 UUIDv4 使用者
        new_user = self.user_repo.create_user(display_name=default_display_name)
        logger.info("已核發新應用程式使用者身分: user_id=%s", new_user.user_id)
        return new_user
