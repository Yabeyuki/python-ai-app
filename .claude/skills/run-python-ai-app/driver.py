"""Streamlit アプリをヘッドレスブラウザで操作するドライバー（エージェント用ツール）。

標準入力から 1 行 1 コマンドで読み、Playwright（Edge / Chromium）で実行する。

    .venv\\Scripts\\python.exe .claude\\skills\\run-python-ai-app\\driver.py [--dummy-key] < commands.txt

既定ではポート 8502 に Streamlit を新しく起動し、終了時に止める。
起動済みのサーバーに繋ぐときは --url http://localhost:8501 を付ける。
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

UNIT = Path(__file__).resolve().parents[3]
SHOTS = UNIT / ".claude" / "skills" / "run-python-ai-app" / "shots"


def wait_healthy(url: str, timeout: float = 60) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{url}/_stcore/health", timeout=2) as r:
                if r.read() == b"ok":
                    return
        except OSError:
            pass
        time.sleep(0.5)
    raise SystemExit(f"Streamlit が {timeout} 秒以内に起動しませんでした: {url}")


def start_server(port: int, dummy_key: bool) -> subprocess.Popen:
    env = os.environ.copy()
    if dummy_key:
        # .env より環境変数が優先される（load_dotenv は上書きしない）ので、API を呼ばずに済む
        env["GEMINI_API_KEY"] = "dummy-key-for-ui-test"
    env["PYTHONIOENCODING"] = "utf-8"
    log = open(UNIT / ".claude" / "skills" / "run-python-ai-app" / "streamlit.log", "w", encoding="utf-8")
    return subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", "app.py",
         "--server.headless", "true", "--server.port", str(port),
         "--browser.gatherUsageStats", "false"],
        cwd=UNIT, env=env, stdout=log, stderr=subprocess.STDOUT,
    )


def settle(page: Page, timeout: float = 120) -> None:
    """Streamlit の再実行が終わるまで待つ。

    Streamlit 1.64 は「Running...」の文字を出さず、実行中アイコンも操作から少し遅れて出る。
    そのため、実行中アイコンが 1.5 秒続けて消えている状態になるまで待つ。
    """
    running = page.locator(
        '[data-testid="stStatusWidgetRunningIcon"], [data-testid="stStatusWidgetRunningManIcon"]'
    )
    deadline = time.time() + timeout
    quiet_since = time.time()
    while time.time() < deadline:
        if running.count():
            quiet_since = time.time()
        elif time.time() - quiet_since >= 1.5:
            return
        page.wait_for_timeout(200)


def run(page: Page, url: str, line: str) -> None:
    cmd, _, arg = line.partition(" ")
    arg = arg.strip()
    if cmd == "goto":
        page.goto(arg or url)
        page.get_by_test_id("stSidebar").wait_for()
    elif cmd == "page":  # サイドバーのページを表示名の一部で選ぶ
        page.get_by_test_id("stSidebar").get_by_text(arg).first.click()
    elif cmd == "fill":  # fill <ラベル> | <値>
        label, _, value = arg.partition("|")
        page.get_by_label(label.strip(), exact=True).first.fill(value.strip())
    elif cmd == "click":  # ボタンの表示名
        page.get_by_role("button", name=arg).first.click()
    elif cmd == "chat":  # st.chat_input に入力して送信
        box = page.get_by_test_id("stChatInputTextArea")
        box.fill(arg)
        box.press("Enter")
    elif cmd == "wait":
        page.get_by_text(arg).first.wait_for(timeout=120_000)
    elif cmd == "ss":
        SHOTS.mkdir(parents=True, exist_ok=True)
        path = SHOTS / f"{arg or int(time.time())}.png"
        page.screenshot(path=str(path), full_page=True)
        print(f"screenshot: {path}")
    elif cmd == "text":
        print(page.get_by_test_id("stMain").inner_text())
    elif cmd == "errors":
        alerts = page.locator('[data-testid="stAlert"], [data-testid="stException"]')
        texts = [alerts.nth(i).inner_text() for i in range(alerts.count())]
        print("alerts:", texts or "なし")
    elif cmd == "sleep":
        page.wait_for_timeout(float(arg) * 1000)
    else:
        raise SystemExit(f"不明なコマンド: {cmd}")
    settle(page)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", help="起動済みサーバーの URL（指定するとサーバーを起動しない）")
    ap.add_argument("--port", type=int, default=8502)
    ap.add_argument("--dummy-key", action="store_true", help="ダミーの API キーで起動する（API を呼ばない）")
    ap.add_argument("--headed", action="store_true")
    args = ap.parse_args()

    server = None
    url = args.url or f"http://localhost:{args.port}"
    if not args.url:
        server = start_server(args.port, args.dummy_key)
    try:
        wait_healthy(url)
        with sync_playwright() as p:
            channel = os.getenv("DRIVER_BROWSER_CHANNEL", "msedge")
            browser = p.chromium.launch(channel=channel or None, headless=not args.headed)
            page = browser.new_page(viewport={"width": 1400, "height": 1000}, locale="ja-JP")
            page.goto(url)
            page.get_by_test_id("stSidebar").wait_for()
            settle(page)
            # PowerShell のパイプは先頭に BOM を付けるので utf-8-sig で読む
            script = sys.stdin.buffer.read().decode("utf-8-sig", errors="replace")
            for raw in script.splitlines():
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                print(f"> {line}")
                run(page, url, line)
            browser.close()
    finally:
        if server:
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    main()
