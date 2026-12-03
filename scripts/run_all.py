"""GitHub Actions가 몇 시간마다 실행하는 전체 순서. 한 단계가 실패해도 나머지는 진행."""
import subprocess
import sys
import traceback

from common import ROOT, load, now_kst_str, save

status = {"updated": now_kst_str(), "steps": {}}


def step(name, fn):
    try:
        fn()
        status["steps"][name] = {"ok": True}
    except Exception as e:
        traceback.print_exc()
        status["steps"][name] = {"ok": False, "error": str(e)[:300]}


def dart():
    from collect_dart import collect
    save("ipos.json", {"updated": now_kst_str(), "items": collect()})


def history():
    from calibrate import calibrate
    from collect_dart import stock_code_of
    from update_history import update
    if update(stock_code_of):
        save("weights.json", calibrate(load("history.json", {"items": []})["items"]))


def coins():
    from collect_coins import collect
    save("coin_events.json", collect())


def grade():
    subprocess.run(["node", "scripts/grade.js"], cwd=ROOT, check=True)


def ics():
    subprocess.run([sys.executable, "scripts/make_ics.py"], cwd=ROOT, check=True)


def notify():
    subprocess.run([sys.executable, "scripts/notify.py"], cwd=ROOT, check=True)


for n, f in [("DART 공모주", dart), ("상장 결과", history), ("코인 공지", coins),
             ("판정", grade), ("캘린더", ics), ("텔레그램", notify)]:
    step(n, f)
save("status.json", status)
print(status)
