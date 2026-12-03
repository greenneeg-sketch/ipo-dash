"""처음 한 번만: 수요예측 제도 개편(2025년 7월) 이후 공모주를 모아 상장 결과를 쌓고 가중치를 계산

GitHub Actions 탭에서 'backfill' 워크플로를 수동 실행하면 된다.
"""
from datetime import date

from calibrate import calibrate
from collect_dart import collect, stock_code_of
from common import load, save, today_kst
from update_history import update

START = date(2025, 7, 1)

if __name__ == "__main__":
    days = (today_kst() - START).days
    old = collect(days=days, keep_old=True)
    print(f"과거 공모주 {len(old)}건 수집")
    print(f"상장 결과 {update(stock_code_of, ipos=old)}건 추가")
    res = calibrate(load("history.json", {"items": []})["items"])
    save("weights.json", res)
    print("가중치:", res["weights"], "표본", res["n"])
