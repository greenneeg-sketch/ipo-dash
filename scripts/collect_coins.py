"""업비트·빗썸·코인원 공지에서 이벤트(에어드랍·퀴즈 등)만 골라 data/coin_events.json 저장

거래소들이 공지 API를 공식 제공하지 않아 웹에서 쓰는 주소를 그대로 읽는다.
사이트 구조가 바뀌거나 해외 서버(GitHub)를 막으면 해당 거래소만 실패로 표시된다.
"""
import json
import re

import requests

from common import load, now_kst_str, save

S = requests.Session()
S.headers.update({
    "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15",
    "Accept-Language": "ko-KR,ko;q=0.9",
})

EVENT_RE = re.compile(r"에어드[랍롭]|이벤트|퀴즈|리워드|프로모션|증정|지급|캠페인")
EXCLUDE_RE = re.compile(r"당첨자|결과\s*안내|지급\s*완료|종료|점검|유의\s*종목|상장\s*폐지|입출금")
URGENT_RE = re.compile(r"선착순|퀴즈")


def reward_won(title):
    m = re.search(r"(\d+(?:\.\d+)?)\s*(만)?\s*원", title.replace(",", ""))
    if not m:
        return None
    return round(float(m.group(1)) * (10000 if m.group(2) else 1))


def keep(title):
    if not EVENT_RE.search(title) or EXCLUDE_RE.search(title):
        return False
    w = reward_won(title)
    return not (w is not None and w < 1000)


def upbit():
    r = S.get("https://api-manager.upbit.com/api/v1/announcements",
              params={"os": "web", "page": 1, "per_page": 40, "category": "all"}, timeout=20)
    r.raise_for_status()
    out = []
    for n in r.json().get("data", {}).get("notices", []):
        out.append({"id": f"upbit-{n['id']}", "title": n["title"],
                    "date": (n.get("listed_at") or n.get("first_listed_at") or "")[:10],
                    "url": f"https://upbit.com/service_center/notice?id={n['id']}"})
    return out


def bithumb():
    r = S.get("https://feed.bithumb.com/notice", timeout=20)
    r.raise_for_status()
    out = []
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', r.text, re.S)
    if m:  # Next.js 페이지 데이터에서 공지 배열 찾기
        def walk(o):
            if isinstance(o, dict):
                if "title" in o and ("id" in o or "noticeId" in o):
                    yield o
                for v in o.values():
                    yield from walk(v)
            elif isinstance(o, list):
                for v in o:
                    yield from walk(v)
        for n in walk(json.loads(m.group(1))):
            nid = n.get("id") or n.get("noticeId")
            out.append({"id": f"bithumb-{nid}", "title": n["title"],
                        "date": str(n.get("publicationDateTime") or n.get("createdAt") or "")[:10],
                        "url": f"https://feed.bithumb.com/notice/{nid}"})
    if not out:  # 예비: 링크 태그에서 추출
        for nid, inner in re.findall(r'href="/notice/(\d+)"[^>]*>(.*?)</a>', r.text, re.S):
            t = re.sub(r"<[^>]+>", " ", inner)
            t = re.sub(r"\s+", " ", t).strip()
            if t:
                out.append({"id": f"bithumb-{nid}", "title": t, "date": "",
                            "url": f"https://feed.bithumb.com/notice/{nid}"})
    if not out:
        raise RuntimeError("빗썸 공지 구조를 읽지 못함")
    return out


def coinone():
    r = S.get("https://coinone.co.kr/info/notice", timeout=20)
    r.raise_for_status()
    out = []
    for nid, inner in re.findall(r'href="/info/notice/(\d+)"[^>]*>(.*?)</a>', r.text, re.S):
        t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", inner)).strip()
        if t:
            out.append({"id": f"coinone-{nid}", "title": t, "date": "",
                        "url": f"https://coinone.co.kr/info/notice/{nid}"})
    if not out:
        raise RuntimeError("코인원 공지 구조를 읽지 못함 (자바스크립트로만 그려지는 페이지일 수 있음)")
    return out


SOURCES = {"업비트": upbit, "빗썸": bithumb, "코인원": coinone}


def collect():
    prev = load("coin_events.json", {"items": []})
    known = {i["id"]: i for i in prev.get("items", [])}
    status = {}
    for name, fn in SOURCES.items():
        try:
            rows = fn()
            status[name] = {"ok": True, "count": len(rows)}
            for row in rows:
                if not keep(row["title"]) or row["id"] in known:
                    continue
                row.update({"exchange": name, "urgent": bool(URGENT_RE.search(row["title"])),
                            "rewardWon": reward_won(row["title"]), "found": now_kst_str()})
                known[row["id"]] = row
        except Exception as e:
            status[name] = {"ok": False, "error": str(e)[:200]}
    items = sorted(known.values(), key=lambda i: i.get("found", ""), reverse=True)[:80]
    return {"updated": now_kst_str(), "status": status, "items": items}


if __name__ == "__main__":
    res = collect()
    save("coin_events.json", res)
    print(res["status"])
