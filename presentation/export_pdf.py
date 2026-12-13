"""
一鍵將 HTML 簡報原檔匯出為 16:9 向量 PDF (使用本機 Chrome/Edge Headless)
執行方式：
    python presentation/export_pdf.py
"""

import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
HTML_PATH = BASE_DIR / "presentation" / "LoL_AI_Analyst_簡報原檔.html"
PDF_PATH = BASE_DIR / "LoL_AI_Analyst_專案成果簡報.pdf"

BROWSER_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]


def export_pdf() -> None:
    browser = next((b for b in BROWSER_CANDIDATES if Path(b).exists()), None)
    if not browser:
        print("❌ 找不到 Chrome 或 Edge 瀏覽器，無法自動匯出 PDF。")
        sys.exit(1)

    file_url = HTML_PATH.resolve().as_uri()
    cmd = [
        browser,
        "--headless",
        "--disable-gpu",
        "--no-pdf-header-footer",
        f"--print-to-pdf={PDF_PATH}",
        file_url,
    ]
    print(f"正在使用 {Path(browser).name} 匯出 PDF...")
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 or not PDF_PATH.exists():
        print("❌ 匯出失敗：", res.stderr)
        sys.exit(1)

    size_kb = PDF_PATH.stat().st_size / 1024.0
    print(f"✅ PDF 匯出成功：{PDF_PATH} ({size_kb:.1f} KB)")


if __name__ == "__main__":
    export_pdf()
