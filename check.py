import os
import re
import time
import unicodedata
import requests
from playwright.sync_api import sync_playwright

LINE_CHANNEL_ACCESS_TOKEN = os.environ["LINE_TOKEN"]
LINE_USER_ID = os.environ["LINE_USER_ID"]

BASE_URL = "https://ticket.bleague.jp/clubs/ir/events"

TARGET_SEATS = [
    "コートエンド席3 1列",
    "コートエンド席4 1列",
    "コートサイド席5 1列",
    "コートエンド席6 1列",
    "コートエンド席7 1列",
]

SOLD_OUT_WORDS = ["売切れ", "売り切れ", "空席なし", "予定枚数終了", "販売終了", "SOLD OUT", "完売", "受付終了"]

def normalize_text(text: str) -> str:
    return unicodedata.normalize("NFKC", text).strip()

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

def extract_match_details(text: str, match_index: int) -> str:
    """画面テキストから「日付・曜日」「開始時間」「対戦相手」「会場」を分かりやすく抽出する"""
    lines = [normalize_text(line) for line in text.splitlines() if normalize_text(line)]
    
    date_line = ""
    opponent_line = ""
    extra_lines = []

    for i, line in enumerate(lines):
        # ノイズになるボタンや共通タイトルを除外
        if any(skip in line for skip in ["確認する", "チケットをさがす", "りそなグループ", "B.LEAGUE PREMIER", "HOME GAME", "HOME", "AWAY"]):
            continue

        # 日付っぽい行（例: 12/12(土), 2026.12.12, 12月12日(土) など）
        if not date_line and re.search(r"(\d{1,2}[/\.]\d{1,2}|\d{1,2}月\d{1,2}日|\([月火水木金土日]\))", line):
            date_line = line
            # すぐ次の行に時間（15:05など）があればくっつける
            if i + 1 < len(lines) and re.search(r"\d{1,2}:\d{2}", lines[i + 1]):
                date_line += f" {lines[i + 1]}"
            continue

        # 対戦相手っぽい行（「vs」を含む、または茨城ロボッツ以外のチーム名・会場名）
        if not opponent_line and ("vs" in line.lower() or "VS" in line):
            opponent_line = line
            continue

        # その他の短い有効情報（チーム名やアリーナ名など）を予備として確保
        if 2 <= len(line) <= 25 and line not in extra_lines:
            extra_lines.append(line)

    parts = []
    if date_line:
        parts.append(f"📅 {date_line}")
    if opponent_line:
        parts.append(f"🆚 {opponent_line}")
    elif extra_lines:
        parts.append(f"🏟️ {' / '.join(extra_lines[:2])}")

    if parts:
        return " ｜ ".join(parts) + f"（一覧{match_index + 1}番目）"
    return f"一覧{match_index + 1}番目の試合"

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

def check_target_seats_from_lines(page) -> list:
    for _ in range(8):
        page.mouse.wheel(0, 800)
        time.sleep(0.5)

    body_lines = [line.strip() for line in page.inner_text("body").splitlines() if line.strip()]
    print(f"   📄 読み込んだ画面行数: {len(body_lines)} 行")
    detected = []

    for idx, line in enumerate(body_lines):
        clean_line = normalize_text(line)
        clean_no_space = clean_line.replace(" ", "")

        for seat in TARGET_SEATS:
            if seat in clean_line or seat.replace(" ", "") in clean_no_space:
                next_1 = body_lines[idx + 1] if idx + 1 < len(body_lines) else ""
                next_2 = body_lines[idx + 2] if idx + 2 < len(body_lines) else ""

                print(f"      ・確認: {seat} → [{next_1} / {next_2}]")

                if any(ng in next_1 for ng in SOLD_OUT_WORDS):
                    continue

                check_pair = normalize_text(f"{next_1} {next_2}")
                if any(ok in check_pair for ok in ["円/枚", "円/グループ", "残りわずか", "空席あり", "リセール"]):
                    info = f"{seat}（{next_1} {next_2}）"
                    if info not in detected:
                        detected.append(info)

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
                
                # 一覧カード全体（ボタンの4つ上の親要素まで広げて日付・対戦カードを取得）
                match_info = f"一覧{i + 1}番目の試合"
                try:
                    card_text = btn.locator("xpath=ancestor::*[self::li or self::tr or self::div][4]").inner_text(timeout=1000)
                    match_info = extract_match_details(card_text, i)
                except Exception:
                    pass

                btn.click()
                time.sleep(4)

                # クリック後の試合詳細ページからも日付・対戦相手が取れればさらに正確に上書きする
                try:
                    detail_text = page.inner_text("body")[:1200]
                    better_info = extract_match_details(detail_text, i)
                    if "📅" in better_info and ("🆚" in better_info or "🏟️" in better_info):
                        match_info = better_info
                except Exception:
                    pass

                print(f"対象試合: {match_info}")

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

                time.sleep(3)
                hit_seats = check_target_seats_from_lines(page)

                if hit_seats:
                    seat_list_str = "\n・".join(hit_seats)
                    current_url = page.url
                    print(f"🎉 指定席を検知しました！: {hit_seats}")
                    msg = (
                        f"🏀【茨城ロボッツ】指定席の空き・リセールを検知しました！\n\n"
                        f"【試合情報】\n{match_info}\n\n"
                        f"【対象席種】\n・{seat_list_str}\n\n"
                        f"【購入画面】\n{current_url}"
                    )
                    send_line_notification(msg)
                else:
                    print("   ✅ 席種一覧まで到達・指定席はすべて「売切れ」（変化なし）")

            except Exception as e:
                print(f"⚠️ {i + 1}試合目のチェック中にエラー: {e}")

            time.sleep(2)

        browser.close()

if __name__ == "__main__":
    main()
