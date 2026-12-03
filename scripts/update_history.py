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
    skip = {}

    def why(k):
        skip[k] = skip.get(k, 0) + 1

    for i in ipos:
        if i["id"] in done:
            why("이미 있음")
            continue
        if not i.get("listDate"):
            why("상장일 없음")
            continue
        if i["listDate"] > today:
            why("아직 상장 전")
            continue
        if not i.get("offerPrice"):
            why("공모가 없음")
            continue
        code = i.get("stockCode") or stock_code_of(i["id"])
        if not code:
            why("종목코드 없음")
            continue
        try:
            bar = daily_bar(code, i["listDate"])
        except Exception as e:
            why(f"시세 오류 {type(e).__name__}")
            continue
        if not bar:
            why("상장일 시세 없음")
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
    print("상장 결과 건너뛴 이유:", skip)
    hist["items"].sort(key=lambda h: h["listDate"])
    save("history.json", hist)
    return added


if __name__ == "__main__":
    from collect_dart import stock_code_of
    print(f"상장 결과 {update(stock_code_of)}건 추가")
