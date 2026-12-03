"""DART에서 공모주(신규 상장) 일정과 수치를 모아 data/ipos.json 으로 저장

필요: 환경변수 DART_API_KEY (https://opendart.fss.or.kr 에서 무료 발급)
"""
import io
import os
import re
import zipfile
from datetime import date, timedelta

import requests

from common import add_biz_days, kr_holidays, load, save, today_kst
from parse_doc import parse_all, strip_xml

API = "https://opendart.fss.or.kr/api"
KEY = os.environ.get("DART_API_KEY", "")
S = requests.Session()
S.headers["User-Agent"] = "Mozilla/5.0 (personal ipo dashboard)"


def get_json(path, **params):
    params["crtfc_key"] = KEY
    r = S.get(f"{API}/{path}", params=params, timeout=30)
    r.raise_for_status()
    j = r.json()
    if j.get("status") not in ("000", "013"):  # 013 = 데이터 없음
        raise RuntimeError(f"DART {path}: {j.get('status')} {j.get('message')}")
    return j


def list_filings(days=75):
    """회사 지정 없이 검색하면 DART가 기간을 3개월로 제한해서 89일씩 나눠 조회"""
    end = today_kst()
    start = end - timedelta(days=days)
    out = []
    while end > start:
        bgn = max(start, end - timedelta(days=89))
        page = 1
        while True:
            j = get_json("list.json", bgn_de=bgn.strftime("%Y%m%d"), end_de=end.strftime("%Y%m%d"),
                         pblntf_ty="C", pblntf_detail_ty="C001", page_no=page, page_count=100)
            out += j.get("list", [])
            if page >= int(j.get("total_page", 1) or 1):
                break
            page += 1
        end = bgn - timedelta(days=1)
    return out


def pick(d, *keys):
    for k in keys:
        v = d.get(k)
        if v not in (None, "", "-"):
            return v
    return None


def parse_period(s):
    """'2026년 01월 20일 ~ 2026년 01월 21일' 또는 '2026.01.20 ~ 2026.01.21' → (시작, 끝)"""
    ds = re.findall(r"(20\d{2})\D{1,3}(\d{1,2})\D{1,3}(\d{1,2})", s or "")
    if not ds:
        return None, None
    conv = [f"{y}-{int(m):02d}-{int(d):02d}" for y, m, d in ds]
    return conv[0], conv[-1]


def won(s):
    try:
        return float(str(s).replace(",", "").strip())
    except ValueError:
        return None


def equity_info(corp_code, rcept_dt):
    d = date(int(rcept_dt[:4]), int(rcept_dt[4:6]), int(rcept_dt[6:8]))
    j = get_json("estkRs.json", corp_code=corp_code,
                 bgn_de=(d - timedelta(days=3)).strftime("%Y%m%d"),
                 end_de=(d + timedelta(days=3)).strftime("%Y%m%d"))
    info = {"underwriters": []}
    for g in j.get("group", []):
        title = g.get("title", "")
        rows = g.get("list", [])
        if not rows:
            continue
        if "일반" in title:
            r = rows[-1]
            info["subPeriod"] = pick(r, "sbd") or next(
                (v for v in r.values() if isinstance(v, str) and "~" in v and re.search(r"20\d{2}", v)), None)
            info["payDate"] = pick(r, "pymd")
        elif "증권" in title and "종류" in title:
            r = rows[0]
            info["offerPriceRaw"] = won(pick(r, "slprc") or "")
            info["method"] = pick(r, "slmthn")
            info["shares"] = won(pick(r, "stkcnt") or "")
        elif "인수" in title:
            for r in rows:
                nm = pick(r, "actnmn") or next(
                    (v for v in r.values() if isinstance(v, str) and re.search(r"(증권|투자)$", v)), None)
                if nm and nm not in info["underwriters"]:
                    info["underwriters"].append(nm)
    return info


def document_text(rcept_no):
    r = S.get(f"{API}/document.xml", params={"crtfc_key": KEY, "rcept_no": rcept_no}, timeout=60)
    r.raise_for_status()
    try:
        z = zipfile.ZipFile(io.BytesIO(r.content))
    except zipfile.BadZipFile:
        return ""
    parts = []
    for n in z.namelist():
        raw = z.read(n)
        for enc in ("utf-8", "euc-kr", "cp949"):
            try:
                parts.append(raw.decode(enc))
                break
            except UnicodeDecodeError:
                continue
    return strip_xml(" ".join(parts))


def stock_code_of(corp_code):
    try:
        return get_json("company.json", corp_code=corp_code).get("stock_code") or None
    except Exception:
        return None


def collect(days=75, keep_old=False, prev_file="ipos.json"):
    if not KEY:
        raise RuntimeError("DART_API_KEY 환경변수가 없습니다")
    hol = kr_holidays([today_kst().year, today_kst().year + 1])
    filings = list_filings(days)
    # 상장 전 기업(기타법인 E)만, 회사별 최신 신고서(정정 포함) 1건
    latest = {}
    for f in filings:
        if f.get("corp_cls") not in ("E", "N") and f.get("stock_code"):
            continue
        cur = latest.get(f["corp_code"])
        if not cur or f["rcept_no"] > cur["rcept_no"]:
            latest[f["corp_code"]] = f

    prev = {x["id"]: x for x in load(prev_file, {}).get("items", [])}
    items = []
    for corp_code, f in latest.items():
        name = f["corp_name"]
        try:
            info = equity_info(corp_code, f["rcept_dt"])
        except Exception as e:
            info = {"error": str(e)}
        method = info.get("method") or ""
        if method and "공모" not in method:
            continue  # 주주배정 유상증자 등 제외
        p = prev.get(corp_code, {})
        parsed = {}
        if p.get("rcept_no") != f["rcept_no"]:  # 새 신고서일 때만 본문 다시 읽기
            try:
                parsed = parse_all(document_text(f["rcept_no"]))
            except Exception as e:
                parsed = {"parseError": str(e)}
        sub_start, sub_end = parse_period(info.get("subPeriod") or parsed.get("subPeriod"))
        item = dict(p)  # 이전 값 유지 후 덮어쓰기
        item.update({
            "id": corp_code,
            "name": name,
            "isSpac": bool(re.search(r"스팩|기업인수목적", name)),
            "rcept_no": f["rcept_no"],
            "dartUrl": f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={f['rcept_no']}",
            "underwriters": info.get("underwriters") or p.get("underwriters") or [],
            "subStart": sub_start or p.get("subStart"),
            "subEnd": sub_end or p.get("subEnd"),
        })
        for k, v in parsed.items():
            if v is not None:
                item[k] = v
        if not item.get("offerPrice") and info.get("offerPriceRaw"):
            item["offerPrice"] = info["offerPriceRaw"]
        if item.get("isSpac") and not item.get("offerPrice"):
            item["offerPrice"] = 2000
        if item.get("subEnd"):
            y, m, d = map(int, item["subEnd"].split("-"))
            item["refund"] = add_biz_days(date(y, m, d), 2, hol).isoformat()
        items.append(item)

    # 청약 끝난 지 60일 넘은 건 정리
    cutoff = (today_kst() - timedelta(days=60)).isoformat()
    if not keep_old:
        items = [i for i in items if (i.get("subEnd") or "9999") >= cutoff]
    items.sort(key=lambda i: i.get("subStart") or "9999")
    return items


if __name__ == "__main__":
    from common import now_kst_str
    its = collect()
    save("ipos.json", {"updated": now_kst_str(), "items": its})
    print(f"공모주 {len(its)}건 저장")
