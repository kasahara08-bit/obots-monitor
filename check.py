import os
import time
import requests
from playwright.sync_api import sync_playwright

# GitHub Secrets（金庫）からLINEの情報を読み込む
LINE_CHANNEL_ACCESS_TOKEN = os.environ["LINE_TOKEN"]
LINE_USER_ID = os.environ["LINE_USER_ID"]

BASE_URL = "https://ticket.bleague.jp/clubs/ir/events"

# 狙いたい席種リスト
TARGET_SEATS = [
    "コートエンド席3 1列",
    "コートエンド席4 1列",
    "コートサイド席5 1列",
    "コートエンド席6 1列",
    "コートエンド席7 1列",
]

# 枠内にこれらが含まれていたら「売り切れ」とみなして除外するワード
SOLD_OUT_KEYWORDS = ["空席なし", "予定枚数終了", "販売終了", "SOLD OUT", "完売", "受付終了"]

# 枠内にこれらが出ていたら「買える・リセールあり」と判定するワード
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
    print("✅ LINEに通知を送りました！")

def close_cookie_popup(page):
    """「Cookie」と書かれた同意ダイアログだけを閉じる（購入画面のポップアップは閉じない）"""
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
    """指定した文字を含むボタンやリンクを探してクリックする"""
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
            try:
                visible_btns = [b.strip() for b in page.locator("button:visible, a:visible").all_inner_texts() if b.strip()]
                print(f"   ⚠️ 「{text}」が見つかりません。現在の画面のボタン候補: {visible_btns[:10]}")
            except Exception:
                pass
            return False

def check_target_seats(page) -> list:
    """席種一覧画面で、指定した5席種の「空席あり」をチェックする"""
    detected = []
    blocks = page.locator("li, tr, div[class*='ticket'], div[class*='seat'], div[class*='item'], div[class*='row'], label").all()

    for block in blocks:
        try:
            raw_text = block.inner_text(timeout=1000)
            if not raw_text or len(raw_text) > 300:
                continue

            clean_text = normalize_text(raw_text)

            for seat in TARGET_SEATS:
                if seat in clean_text or seat.replace(" ", "") in clean_text.replace(" ", ""):
                    is_sold_out = any(ng in clean_text for ng in SOLD_OUT_KEYWORDS)
                    has_available = any(ok in clean_text for ok in AVAILABLE_KEYWORDS)

                    if has_available and not is_sold_out:
                        if seat not in detected:
                            detected.append(seat)
        except Exception:
            continue

    return detected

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

        print(f"一覧ページを開きます: {BASE_URL}")
        page.goto(BASE_URL, wait_until="domcontentloaded", timeout=30000)
        time.sleep(4)
        close_cookie_popup(page)

        # 「確認する」ボタンの総数を取得
        confirm_buttons = page.locator("button:has-text('確認する'), a:has-text('確認する')")
        total_matches = confirm_buttons.count()
        print(f"見つかった試合数（確認するボタン）: {total_matches} 件")

        for i in range(total_matches):
            try:
                print(f"\n--- {i + 1} / {total_matches} 試合目をチェック中 ---")
                page.goto(BASE_URL, wait_until="domcontentloaded", timeout=30000)
                time.sleep(3)
                close_cookie_popup(page)

                btn = page.locator("button:has-text('確認する'), a:has-text('確認する')").nth(i)
                match_info = f"第{i + 1}試合"
                try:
                    parent_text = btn.locator("xpath=ancestor::*[self::li or self::tr or self::div][2]").inner_text(timeout=1000)
                    lines = [line.strip() for line in parent_text.splitlines() if line.strip() and "確認する" not in line]
                    if lines:
                        match_info = " / ".join(lines[:3])
                except Exception:
                    pass

                print(f"対象試合: {match_info}")
                btn.click()
                time.sleep(4)

                # 順番にボタンをクリックして席種一覧まで進む
                steps = [
                    "チケットをさがす",
                    "チケット購入に進む",
                    "席種からさがす",
                    "条件を確定して席種一覧に進む",
                ]

                step_success = True
                for step_text in steps:
                    if not click_button_by_text(page, step_text):
                        print(f"   ⏭️ 「{step_text}」に進めないためこの試合をスキップします")
                        step_success = False
                        break

                if not step_success:
                    continue

                # 席種一覧画面で5席種をチェック
                time.sleep(3)
                hit_seats = check_target_seats(page)

                if hit_seats:
                    seat_list_str = "\n・".join(hit_seats)
                    current_url = page.url
                    print(f"🎉 指定席を検知しました！: {hit_seats}")
                    msg = (
                        f"🏀【茨城ロボッツ】指定席の「空席あり」を検知しました！\n\n"
                        f"試合：\n{match_info}\n\n"
                        f"対象席種：\n・{seat_list_str}\n\n"
                        f"購入画面：\n{current_url}"
                    )
                    send_line_notification(msg)
                else:
                    print("   ✅ 席種一覧まで到達・すべて「空席なし」（変化なし）")

            except Exception as e:
                print(f"⚠️ {i + 1}試合目のチェック中にエラー: {e}")

            time.sleep(2)

        browser.close()

if __name__ == "__main__":
    main()
