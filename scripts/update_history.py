"""상장이 끝난 공모주의 상장일 시가·고가를 가져와 data/history.json 에 쌓는다.

9시~9시 5분 고가는 무료로 얻기 어려워 '시가'를 매도가 근사치로 쓴다.
시세: 네이버 금융 일봉 차트 (fchart)
"""
import re

import requests

from common import load, save, today_kst

S = requests.Session()
S.headers["User-Agent"] = "Mozilla/5.0"


def daily_bar(code, day):
    r = S.get("https://fchart.stock.naver.com/sise.nhn",
              params={"symbol": code, "timeframe": "day", "count": 30, "requestType": 0}, timeout=20)
    r.raise_for_status()
    ymd = day.replace("-", "")
    for m in re.finditer(r'data="([^"]+)"', r.text):
        f = m.group(1).split("|")  # 날짜|시가|고가|저가|종가|거래량
        if f[0] == ymd:
            return {"open": float(f[1]), "high": float(f[2]), "close": float(f[4])}
    return None


def update(stock_code_of, ipos=None):
    ipos = ipos if ipos is not None else load("ipos.json", {"items": []})["items"]
    hist = load("history.json", {"items": []})
    done = {h["id"] for h in hist["items"]}
    today = today_kst().isoformat()
    added = 0
    for i in ipos:
        if i["id"] in done or not i.get("listDate") or i["listDate"] > today or not i.get("offerPrice"):
            continue
        code = i.get("stockCode") or stock_code_of(i["id"])
        if not code:
            continue
        bar = daily_bar(code, i["listDate"])
        if not bar:
            continue
        p = i["offerPrice"]
        hist["items"].append({
            "id": i["id"], "name": i["name"], "listDate": i["listDate"], "isSpac": i.get("isSpac", False),
            "lockup": i.get("lockup"), "float": i.get("float"), "instComp": i.get("instComp"), "band": i.get("band"),
            "offerPrice": p, "open": bar["open"], "high": bar["high"],
            "openReturn": round((bar["open"] / p - 1) * 100, 2),
            "highReturn": round((bar["high"] / p - 1) * 100, 2),
        })
        added += 1
    hist["items"].sort(key=lambda h: h["listDate"])
    save("history.json", hist)
    return added


if __name__ == "__main__":
    from collect_dart import stock_code_of
    print(f"상장 결과 {update(stock_code_of)}건 추가")
