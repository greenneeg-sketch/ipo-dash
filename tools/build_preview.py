"""미리보기용: logic.js와 샘플 데이터를 index.html 하나에 넣은 preview.html 생성 (저장소엔 안 올림)"""
import json
import os
import random
from datetime import date, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = date(2026, 12, 3)
iso = lambda d: d.isoformat()  # noqa: E731

random.seed(7)
hist = []
for k in range(42):
    lock = round(random.uniform(30, 95), 1)
    flo = round(random.uniform(15, 45), 1)
    comp = round(random.uniform(150, 1500))
    ret = (lock - 60) * 2.2 + (30 - flo) * 3 + (comp - 800) / 25 + random.gauss(0, 25)
    hist.append({"id": f"h{k}", "name": f"과거샘플{k}", "lockup": lock, "float": flo, "instComp": comp,
                 "band": random.choice(["상단초과", "상단", "밴드내"]), "openReturn": round(ret, 1)})

ipos = {"updated": "2026-12-03 10:07", "sample": True, "items": [
    {"id": "s1", "name": "샘플로보틱스", "underwriters": ["NH투자증권", "한국투자증권"], "subStart": iso(T), "subEnd": iso(T + timedelta(1)),
     "refund": iso(T + timedelta(4)), "listDate": iso(T + timedelta(9)), "offerPrice": 23000, "bandLow": 18000, "bandHigh": 21000,
     "band": "상단초과", "lockup": 88.4, "float": 21.3, "instComp": 1240, "minShares": 10},
    {"id": "s2", "name": "샘플바이오텍", "underwriters": ["미래에셋증권"], "subStart": iso(T + timedelta(1)), "subEnd": iso(T + timedelta(4)),
     "refund": iso(T + timedelta(6)), "offerPrice": 12000, "bandLow": 12000, "bandHigh": 14500, "band": "하단",
     "lockup": 34.0, "float": 38.2, "instComp": 210, "minShares": 20},
    {"id": "s3", "name": "샘플스팩12호", "isSpac": True, "underwriters": ["KB증권"], "subStart": iso(T + timedelta(5)), "subEnd": iso(T + timedelta(6)),
     "refund": iso(T + timedelta(8)), "offerPrice": 2000, "minShares": 10},
    {"id": "s4", "name": "샘플에너지", "underwriters": ["삼성증권"], "subStart": iso(T + timedelta(7)), "subEnd": iso(T + timedelta(8)),
     "refund": iso(T + timedelta(12)), "offerPrice": 31000, "bandLow": 26000, "bandHigh": 31000, "band": "상단", "lockup": 61.0, "minShares": 10},
    {"id": "s5", "name": "샘플소프트", "underwriters": ["키움증권"], "subStart": iso(T - timedelta(6)), "subEnd": iso(T - timedelta(5)),
     "refund": iso(T - timedelta(3)), "listDate": iso(T + timedelta(1)), "offerPrice": 15000, "band": "상단", "lockup": 72.5, "float": 27.0, "instComp": 880},
]}
coins = {"updated": "2026-12-03 10:07", "status": {"업비트": {"ok": True}, "빗썸": {"ok": True}, "코인원": {"ok": False, "error": "예시: 구조를 읽지 못함"}},
         "items": [
             {"id": "u1", "exchange": "업비트", "title": "[이벤트] 샘플코인(SMP) 거래하고 최대 2만원 받기", "url": "#", "urgent": False, "found": "2026-12-03 10:07"},
             {"id": "u2", "exchange": "업비트", "title": "[퀴즈] 선착순 퀴즈 이벤트 – 정답 맞히고 1만원 상당 코인", "url": "#", "urgent": True, "found": "2026-12-03 07:07"},
             {"id": "b1", "exchange": "빗썸", "title": "[에어드랍] 신규 상장 기념 에어드랍 이벤트", "url": "#", "urgent": False, "found": "2026-12-02 22:07"}]}
data = {"ipos.json": ipos, "coin_events.json": coins, "history.json": {"items": hist},
        "weights.json": {}, "manual.json": {}, "status.json": {"steps": {"DART 공모주": {"ok": True}, "코인 공지": {"ok": True}, "캘린더": {"ok": True}}}}

html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
logic = open(os.path.join(ROOT, "logic.js"), encoding="utf-8").read()
inject = "<script>window.__DATA__=" + json.dumps(data, ensure_ascii=False) + ";</script>\n<script>\n" + logic + "\n</script>"
html = html.replace('<script src="logic.js"></script>', inject)
os.makedirs(os.path.join(ROOT, "build"), exist_ok=True)
open(os.path.join(ROOT, "build", "preview.html"), "w", encoding="utf-8").write(html)
print("build/preview.html")
