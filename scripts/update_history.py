"""상장이 끝난 공모주의 상장일 시가·고가를 가져와 data/history.json 에 쌓는다.

9시~9시 5분 고가는 무료로 얻기 어려워 '시가'를 매도가 근사치로 쓴다.
시세: 네이버 금융 일봉 차트 (fchart)
"""
import re
from datetime import date, timedelta

import requests

from common import load, save, today_kst

S = requests.Session()
S.headers["User-Agent"] = "Mozilla/5.0"


def bars(code, count=400):
    r = S.get("https://fchart.stock.naver.com/sise.nhn",
              params={"symbol": code, "timeframe": "day", "count": count, "requestType": 0}, timeout=20)
    r.raise_for_status()
    out = []
    for m in re.finditer(r'data="([^"]+)"', r.text):
        f = m.group(1).split("|")  # 날짜|시가|고가|저가|종가|거래량
        out.append({"date": f"{f[0][:4]}-{f[0][4:6]}-{f[0][6:8]}", "open": float(f[1]), "high": float(f[2]), "close": float(f[4])})
    return sorted(out, key=lambda b: b["date"])


def listing_bar(code, list_date=None, sub_end=None):
    """상장일 봉. 상장일을 모르면 청약 마감 뒤 첫 거래일(차트의 첫 봉)을 상장일로 본다"""
    bs = bars(code)
    if not bs:
        return None
    if list_date:
        return next((b for b in bs if b["date"] == list_date), None)
    first = bs[0]
    if sub_end and sub_end < first["date"] <= (date.fromisoformat(sub_end) + timedelta(days=60)).isoformat():
        return first
    return None


def update(stock_code_of, ipos=None):
    ipos = ipos if ipos is not None else load("ipos.json", {"items": []})["items"]
    hist = load("history.json", {"items": []})
    done = {h["id"] for h in hist["items"]}
    today = today_kst().isoformat()
    added = 0
    skip = {}

    def why(k):
        skip[k] = skip.get(k, 0) + 1

    for i in ipos:
        if i["id"] in done:
            h = next(x for x in hist["items"] if x["id"] == i["id"])
            for k in ("lockup", "float", "instComp", "band"):  # 나중에 읽힌 수치는 채워 넣기
                if h.get(k) is None and i.get(k) is not None:
                    h[k] = i[k]
            why("이미 있음")
            continue
        if i.get("listDate") and i.get("subEnd") and i["listDate"] <= i["subEnd"]:
            i = dict(i, listDate=None)  # 청약보다 앞선 상장일은 잘못 읽은 값
        if i.get("listDate") and i["listDate"] > today:
            why("아직 상장 전")
            continue
        if not i.get("listDate") and not i.get("subEnd"):
            why("청약일·상장일 모두 없음")
            continue
        if not i.get("offerPrice"):
            why("공모가 없음")
            continue
        code = i.get("stockCode") or stock_code_of(i["id"])
        if not code:
            why("종목코드 없음(미상장)")
            continue
        try:
            bar = listing_bar(code, i.get("listDate"), i.get("subEnd"))
        except Exception as e:
            why(f"시세 오류 {type(e).__name__}")
            continue
        if not bar:
            why("상장일 시세 없음")
            continue
        i["listDate"] = bar["date"]
        p = i["offerPrice"]
        hist["items"].append({
            "id": i["id"], "name": i["name"], "listDate": i["listDate"], "isSpac": i.get("isSpac", False),
            "lockup": i.get("lockup"), "float": i.get("float"), "instComp": i.get("instComp"), "band": i.get("band"),
            "offerPrice": p, "open": bar["open"], "high": bar["high"],
            "openReturn": round((bar["open"] / p - 1) * 100, 2),
            "highReturn": round((bar["high"] / p - 1) * 100, 2),
        })
        added += 1
    print("상장 결과 건너뛴 이유:", skip)
    hist["items"].sort(key=lambda h: h["listDate"])
    save("history.json", hist)
    return added


if __name__ == "__main__":
    from collect_dart import stock_code_of
    print(f"상장 결과 {update(stock_code_of)}건 추가")
