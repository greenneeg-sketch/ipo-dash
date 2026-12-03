"""새로 잡힌 공모주·코인 이벤트를 텔레그램으로 보낸다.

필요: 환경변수 TELEGRAM_TOKEN(봇 토큰), TELEGRAM_CHAT_ID(내 채팅 id)
보낸 항목은 data/seen.json 에 기록해 중복 발송하지 않는다.
"""
import os

import requests

from common import load, save

TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
CHAT = os.environ.get("TELEGRAM_CHAT_ID", "")
SITE = os.environ.get("SITE_URL", "")


def send(text):
    r = requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage",
                      json={"chat_id": CHAT, "text": text, "disable_web_page_preview": True}, timeout=20)
    r.raise_for_status()


def messages(ipos, grades, coins, seen):
    msgs, new_seen = [], set(seen)
    for i in ipos:
        g = grades.get(i["id"], "")
        key = f"ipo-{i['id']}-{g}"  # 판정이 바뀌면(수요예측 결과 반영 등) 다시 알림
        if key in seen or not i.get("subStart"):
            continue
        new_seen.add(key)
        uw = ", ".join(i.get("underwriters", [])) or "-"
        msgs.append(f"📈 공모주 [{g or '판정 전'}] {i['name']}\n청약 {i['subStart']}~{i.get('subEnd', '')} · 주관 {uw}"
                    + (f"\n{SITE}" if SITE else ""))
    for c in coins:
        if c["id"] in seen:
            continue
        new_seen.add(c["id"])
        head = "🚨 선착순/퀴즈" if c.get("urgent") else "🪙 코인 이벤트"
        msgs.append(f"{head} · {c['exchange']}\n{c['title']}\n{c['url']}")
    return msgs, sorted(new_seen)


if __name__ == "__main__":
    ipos = load("ipos.json", {"items": []})["items"]
    grades = load("grades.json", {})
    coins = load("coin_events.json", {"items": []})["items"]
    seen = load("seen.json", [])
    first_run = not seen
    msgs, new_seen = messages(ipos, grades, coins, seen)
    if TOKEN and CHAT and not first_run:  # 첫 실행 땐 기존 것 몰아 보내지 않음
        for m in msgs[:15]:
            send(m)
    save("seen.json", new_seen)
    print(f"알림 {len(msgs)}건" + (" (첫 실행이라 기록만)" if first_run else ""))
