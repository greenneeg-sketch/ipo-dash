"""진단용: DART 실제 응답과 공시 본문 일부를 debug/ 폴더에 저장 (수집 규칙을 고치기 위한 자료)"""
import json
import os
import re
from collections import Counter
from datetime import timedelta

from collect_dart import document_text, get_json, list_filings
from common import ROOT, today_kst

OUT = os.path.join(ROOT, "debug")
os.makedirs(OUT, exist_ok=True)
KEYS = ["청약기일", "청약일", "공모희망", "희망공모", "확정공모", "공모가액", "의무보유", "확약", "미확약",
        "경쟁률", "유통가능", "상장예정", "매매개시", "최소청약", "청약단위"]


def dump(name, obj):
    with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
        if isinstance(obj, str):
            f.write(obj)
        else:
            json.dump(obj, f, ensure_ascii=False, indent=1)


# 0) 접수번호를 주면 본문 전체만 저장하고 끝 (빠른 진단)
if os.environ.get("DEBUG_RCEPTS"):
    for r in os.environ["DEBUG_RCEPTS"].split(","):
        dump(f"full_{r}.txt", document_text(r))
    raise SystemExit(0)

# 1) 최근 신고서 제목 분포
fl = list_filings(int(os.environ.get("DEBUG_DAYS", "60")))
dump("list_sample.json", fl[:15])
dump("report_names.json", Counter(re.sub(r"\[.*?\]", "", f["report_nm"]).strip() for f in fl).most_common())

# 2) 실제 공모주 3곳: 증권신고서 주요정보 원본 + 본문 키워드 주변
targets = (os.environ.get("DEBUG_CORPS") or "이노보테라퓨틱스,엔키화이트햇").split(",")
fl_long = list_filings(int(os.environ.get("DEBUG_DAYS", "500")))
for name in targets:
    fs = sorted([f for f in fl_long if f["corp_name"] == name and "지분증권" in f["report_nm"]], key=lambda f: f["rcept_no"])
    if not fs:
        continue
    dump(f"{name}_filings.json", fs)
    last = fs[-1]
    d = last["rcept_dt"]
    from datetime import date
    dd = date(int(d[:4]), int(d[4:6]), int(d[6:]))
    try:
        dump(f"{name}_estkRs.json", get_json("estkRs.json", corp_code=last["corp_code"],
                                             bgn_de=(dd - timedelta(days=3)).strftime("%Y%m%d"),
                                             end_de=(dd + timedelta(days=3)).strftime("%Y%m%d")))
    except Exception as e:
        dump(f"{name}_estkRs.json", {"error": str(e)})
    for g in fs[-2:]:
        dump(f"{name}_full_{g['rcept_no']}.txt", g["report_nm"] + "\n" + document_text(g["rcept_no"]))
    text = document_text(last["rcept_no"])
    parts = [f"총 {len(text)}자\n"]
    for k in KEYS:
        hits = [m.start() for m in re.finditer(k, text)][:3]
        for h in hits:
            parts.append(f"\n=== {k} @{h} ===\n{text[max(0, h - 80):h + 420]}\n")
    dump(f"{name}_doc.txt", "".join(parts))
print("debug 저장 완료", os.listdir(OUT))
