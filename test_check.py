import os
import time
import requests
from playwright.sync_api import sync_playwright

LINE_CHANNEL_ACCESS_TOKEN = os.environ["LINE_TOKEN"]
LINE_USER_ID = os.environ["LINE_USER_ID"]

BASE_URL = "https://ticket.bleague.jp/clubs/ir/events"

# ★テスト対象：コートサイド席5 2列
TEST_TARGET_SEATS = [
    "コートサイド席5 2列",
]

SOLD_OUT_KEYWORDS = ["空席なし", "予定枚数終了", "販売終了", "SOLD OUT", "完売", "受付終了"]
AVAILABLE_KEYWORDS = ["空席あり", "リセール", "残りわずか", "〇", "○", "△"]

def normalize_text(text: str) -> str:
    return text.replace(" ", " ").strip()

def send_line_notification(message: str):
    url = "https://api.line.me/v2/bot/message/push"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {LINE_CHANNEL_ACCESS_TOKEN}"
    }
    data = {
        "to": LINE_USER_ID,
        "messages": [{"type": "text", "text": message}]
    }
    res = requests.post(url, headers=headers, json=data, timeout=10)
    res.raise_for_status()
    print("✅ 【テスト】LINEに通知を送りました！")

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
                        print(f"🍪 Cookieポップアップを閉じました（{btn_word}）")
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

        print(f"【テスト実行】一覧ページを開きます: {BASE_URL}")
        page.goto(BASE_URL, wait_until="domcontentloaded", timeout=30000)
        time.sleep(4)
        close_cookie_popup(page)

        confirm_buttons = page.locator("button:has-text('確認する'), a:has-text('確認する')")
        total_matches = confirm_buttons.count()
        print(f"見つかった試合数: {total_matches} 件")

        for i in range(total_matches):
            try:
                print(f"\n--- {i + 1} / {total_matches} 試合目をテストチェック中 ---")
                page.goto(BASE_URL, wait_until="domcontentloaded", timeout=30000)
                time.sleep(3)
                close_cookie_popup(page)

                btn = page.locator("button:has-text('確認する'), a:has-text('確認する')").nth(i)
                btn.click()
                time.sleep(4)

                steps = [
                    "チケットをさがす",
                    "チケット購入に進む",
                    "席種からさがす",
                    "条件を確定して席種一覧に進む",
                ]

                step_success = True
                for step_text in steps:
                    if not click_button_by_text(page, step_text):
                        print(f"   ⏭️ 「{step_text}」が見つからないためスキップ")
                        step_success = False
                        break

                if not step_success:
                    continue

                time.sleep(3)

                blocks = page.locator("li, tr, div[class*='ticket'], div[class*='seat'], div[class*='item'], div[class*='row'], label").all()
                detected = []
                target_debug_lines = []

                for block in blocks:
                    try:
                        raw_text = block.inner_text(timeout=1000)
                        if not raw_text or len(raw_text) > 300:
                            continue
                        clean_text = normalize_text(raw_text)

                        for seat in TEST_TARGET_SEATS:
                            if seat in clean_text or seat.replace(" ", "") in clean_text.replace(" ", ""):
                                line_preview = clean_text.replace("\n", " / ")
                                if line_preview not in target_debug_lines:
                                    target_debug_lines.append(line_preview)

                                is_sold_out = any(ng in clean_text for ng in SOLD_OUT_KEYWORDS)
                                has_available = any(ok in clean_text for ok in AVAILABLE_KEYWORDS)
                                if has_available and not is_sold_out and seat not in detected:
                                    detected.append(seat)
                    except Exception:
                        continue

                if target_debug_lines:
                    print(f"   🔍 画面上で見つけた該当行の表示: {target_debug_lines[0]}")
                else:
                    print("   ⚠️ 「コートサイド席5 2列」の文字自体が画面内で見つかりませんでした")

                if detected:
                    print(f"   🎉 テスト検知成功！: {detected}")
                    msg = (
                        f"🧪【テスト通知】第{i + 1}試合で検知成功！\n\n"
                        f"検知された席種：\n・" + "\n・".join(detected)
                    )
                    send_line_notification(msg)
                else:
                    print("   変化なし（空席なし）")

            except Exception as e:
                print(f"⚠️ {i + 1}試合目のテスト中にエラー: {e}")

            time.sleep(2)

        browser.close()

if __name__ == "__main__":
    main()
