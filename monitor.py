#!/usr/bin/env python3
"""JAPAN MENSA 入会テストの空き枠を監視し、LINEに通知する(標準ライブラリのみ)。"""
import json, os, re, sys, urllib.request

URL = "https://www.mensa.jp/exam/"
BASE = "https://www.mensa.jp"
STATE_FILE = "state.json"
# 会場(場所)にこの文字列が含まれる枠だけ通知。カンマ区切りで複数指定可
KEYWORDS = [k.strip() for k in os.environ.get("WATCH_KEYWORDS", "東京都").split(",") if k.strip()]


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "mensa-watch (personal use)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", errors="replace")


def parse_open_slots(html):
    """申込ボタン(リンク)が出ている枠を {id: 説明文} で返す。"""
    # 満員/締切の画像と申込リンクを目印に置き換えて、枠ごとに区切る
    html = re.sub(r'<img[^>]*alt="(?:満員|締切)"[^>]*>', " [[CLOSED]] ", html)
    html = re.sub(r'<a[^>]*notice/id/(\d+)[^>]*>', r" [[OPEN:\1]] ", html)
    text = re.sub(r"<[^>]+>", " ", html)
    text = re.sub(r"[ \t\u3000]+", " ", text)
    parts = re.split(r"(\[\[CLOSED\]\]|\[\[OPEN:\d+\]\])", text)
    markers = sum(1 for p in parts if p.startswith("[["))
    if markers == 0:
        raise RuntimeError("ページ構造が想定と違います(枠の目印が見つかりません)")
    slots = {}
    for i in range(1, len(parts), 2):
        m = re.match(r"\[\[OPEN:(\d+)\]\]", parts[i])
        if not m:
            continue
        seg = " ".join(parts[i - 1].split())
        date = re.search(r"日時\s*[:：]\s*(.+?)\s*場所", seg)
        place = re.search(r"場所\s*[:：]\s*(\S+)", seg)
        if not place:
            continue
        slots[m.group(1)] = {
            "date": date.group(1) if date else "?",
            "place": place.group(1),
        }
    return slots


def notify_line(text):
    req = urllib.request.Request(
        "https://api.line.me/v2/bot/message/push",
        data=json.dumps({
            "to": os.environ["LINE_USER_ID"],
            "messages": [{"type": "text", "text": text}],
        }).encode(),
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + os.environ["LINE_CHANNEL_TOKEN"],
        },
    )
    urllib.request.urlopen(req, timeout=30).read()


def main():
    slots = parse_open_slots(fetch(URL))
    hits = {i: s for i, s in slots.items() if any(k in s["place"] for k in KEYWORDS)}

    try:
        notified = set(json.load(open(STATE_FILE)))
    except Exception:
        notified = set()

    new = {i: s for i, s in hits.items() if i not in notified}
    for i, s in new.items():
        msg = f"【メンサ入会テスト 空きあり】\n{s['date']}\n{s['place']}\n{BASE}/exam/index/notice/id/{i}/"
        if os.environ.get("DRY_RUN"):
            print("DRY_RUN:", msg)
        else:
            notify_line(msg)
        print("通知:", i, s)

    # 今も空いている枠だけ記録(満員→再オープンしたら、また通知される)
    json.dump(sorted(hits), open(STATE_FILE, "w"))
    print(f"空き枠(全体){len(slots)}件 / 対象{len(hits)}件 / 新規通知{len(new)}件")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("エラー:", e, file=sys.stderr)
        sys.exit(1)
