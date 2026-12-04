import os
import time
import requests
from playwright.sync_api import sync_playwright

BASE_URL = "https://ticket.bleague.jp/clubs/ir/events"

def close_cookie_popup(page):
    try:
        dialog = page.locator("[data-scope='dialog'][data-state='open'], [role='dialog']")
        if dialog.count() > 0:
            dialog_text = dialog.first.inner_text(timeout=1000)
            if "Cookie" in dialog_text or "クッキー" in dialog_text:
                for btn_word in ["すべて許可", "すべて同意", "同意する", "同意して閉じる", "OK"]:
                    btn = dialog.locator(f"button:has-text('{btn_word}')").first
                    if btn.count() > 0 and btn.is_visible():
                        btn.click()
                        time.sleep(2)
                        return
    except Exception:
        pass

def click_button_by_text(page, text: str, timeout: int = 8000) -> bool:
    close_cookie_popup(page)
    try:
        target = page.locator(f"button:has-text('{text}'), a:has-text('{text}'), [role='button']:has-text('{text}')").first
        target.wait_for(state="visible", timeout=timeout)
        target.click()
        print(f"   👉 「{text}」をクリックしました")
        time.sleep(3)
        return True
    except Exception:
        try:
            target = page.get_by_text(text).first
            target.wait_for(state="visible", timeout=3000)
            target.click()
            print(f"   👉 「{text}」をクリックしました")
            time.sleep(3)
            return True
        except Exception:
            return False

def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage"]
        )
        context = browser.new_context(
            locale="ja-JP",
            viewport={"width": 1280, "height": 800},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        )
        page = context.new_page()

        page.goto(BASE_URL, wait_until="domcontentloaded", timeout=30000)
        time.sleep(4)
        close_cookie_popup(page)

        confirm_buttons = page.locator("button:has-text('確認する'), a:has-text('確認する')")
        total_matches = confirm_buttons.count()
        print(f"見つかった試合数: {total_matches} 件")

        for i in range(total_matches):
            print(f"\n================ {i + 1} / {total_matches} 試合目 ================")
            page.goto(BASE_URL, wait_until="domcontentloaded", timeout=30000)
            time.sleep(3)
            close_cookie_popup(page)

            page.locator("button:has-text('確認する'), a:has-text('確認する')").nth(i).click()
            time.sleep(4)

            steps = [
                "チケットをさがす",
                "チケット購入に進む",
                "席種からさがす",
                "条件を確定して席種一覧に進む",
            ]

            ok = True
            for s in steps:
                if not click_button_by_text(page, s):
                    print(f"   ⏭️ 「{s}」でスキップ")
                    ok = False
                    break
            if not ok:
                continue

            time.sleep(3)

            # 画面をゆっくり一番下までスクロールして全席種を読み込ませる
            for _ in range(6):
                page.mouse.wheel(0, 800)
                time.sleep(0.5)

            # 画面全体のテキストから「コート」周辺の行をすべて抜き出して表示
            body_lines = [line.strip() for line in page.inner_text("body").splitlines() if line.strip()]
            print(f"📄 画面全体の行数: {len(body_lines)} 行")

            for idx, line in enumerate(body_lines):
                if "コート" in line:
                    # 前後2行も含めてそのまま出力する
                    start = max(0, idx - 1)
                    end = min(len(body_lines), idx + 4)
                    snippet = " | ".join(body_lines[start:end])
                    print(f"   🔎 発見: {snippet}")

        browser.close()

if __name__ == "__main__":
    main()
