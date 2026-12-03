"""상장 결과(history.json)로 점수 가중치를 다시 계산해 data/weights.json 에 저장

각 지표와 상장일 시가 수익률의 순위상관(스피어만)을 구해, 양의 상관만 가중치로 쓴다.
표본이 적을 땐 기본값에 가깝게, 쌓일수록 데이터 쪽으로 옮겨간다.
"""
from common import load, now_kst_str, save

PRIOR = {"lockup": 0.35, "float": 0.25, "instComp": 0.25, "band": 0.15}
BAND = {"상단초과": 1, "상단": 0.75, "밴드내": 0.5, "하단": 0.25, "하단미만": 0}
SIGN = {"lockup": 1, "float": -1, "instComp": 1, "band": 1}  # 유통비율은 낮을수록 좋음
K = 30  # 표본 30건일 때 데이터와 기본값 반반


def ranks(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2
        i = j + 1
    return r


def spearman(xs, ys):
    n = len(xs)
    if n < 5:
        return None
    rx, ry = ranks(xs), ranks(ys)
    mx, my = sum(rx) / n, sum(ry) / n
    cov = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    vx = sum((a - mx) ** 2 for a in rx) ** 0.5
    vy = sum((b - my) ** 2 for b in ry) ** 0.5
    return cov / (vx * vy) if vx and vy else None


def calibrate(items):
    items = [h for h in items if not h.get("isSpac") and h.get("openReturn") is not None]
    raw, ns = {}, {}
    for k in PRIOR:
        pairs = []
        for h in items:
            v = BAND.get(h.get("band")) if k == "band" else h.get(k)
            if isinstance(v, (int, float)):
                pairs.append((v * SIGN[k], h["openReturn"]))
        ns[k] = len(pairs)
        c = spearman([a for a, _ in pairs], [b for _, b in pairs]) if pairs else None
        raw[k] = max(c, 0) if c is not None else None
    n = len(items)
    blend = n / (n + K)
    data_w = {k: (v or 0) for k, v in raw.items()}
    tot = sum(data_w.values())
    out = {}
    for k in PRIOR:
        dw = data_w[k] / tot if tot else PRIOR[k]
        out[k] = round(PRIOR[k] * (1 - blend) + dw * blend, 3)
    s = sum(out.values())
    out = {k: round(v / s, 3) for k, v in out.items()}
    return {"weights": out, "n": n, "corr": raw, "pairs": ns, "updated": now_kst_str()}


if __name__ == "__main__":
    res = calibrate(load("history.json", {"items": []})["items"])
    save("weights.json", res)
    print("가중치:", res["weights"], "표본", res["n"])
