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


def is_ipo_filing(f):
    """지분증권 증권신고서와 (일괄신고 아닌) 투자설명서만. 상장 여부는 지금 상태라서 여기서 거르지 않는다"""
    nm = re.sub(r"\[.*?\]", "", f.get("report_nm", "")).strip()
    return nm == "증권신고서(지분증권)" or nm == "투자설명서"


def is_new_listing(method, text):
    """신규 상장 공모인지: 모집방법이 '일반공모'이거나, 본문에 'OO시장 신규상장'"""
    if method:
        return re.sub(r"\s", "", method) == "일반공모"
    return bool(re.search(r"(코스닥|유가증권|코스피|코넥스)\s*시장\s*신규\s*상장", text or ""))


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


def equity_info(corp_code, first_dt):
    """증권신고서 주요정보. 최초 신고일 기준으로 잡혀서 최초 신고일 ~ 오늘로 조회"""
    d = date(int(first_dt[:4]), int(first_dt[4:6]), int(first_dt[6:8]))
    j = get_json("estkRs.json", corp_code=corp_code,
                 bgn_de=(d - timedelta(days=10)).strftime("%Y%m%d"),
                 end_de=today_kst().strftime("%Y%m%d"))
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


def collect(days=75, keep_old=False, prev_file="ipos.json", budget_sec=None):
    import time
    t0 = time.time()
    pending = 0
    if not KEY:
        raise RuntimeError("DART_API_KEY 환경변수가 없습니다")
    hol = kr_holidays([today_kst().year, today_kst().year + 1])
    filings = [f for f in list_filings(days) if is_ipo_filing(f)]
    by_corp = {}
    for f in filings:
        by_corp.setdefault(f["corp_code"], []).append(f)

    prev = {x["id"]: x for x in load(prev_file, {}).get("items", [])}

    def handle(corp_code, allf):
        """회사 하나 처리 → (item 또는 None, 시간초과로 미룸 여부)"""
        allf.sort(key=lambda f: f["rcept_no"])
        fs = [g for g in allf if "증권신고서" in g["report_nm"]]
        if not fs:
            return None, False
        prosp = [g for g in allf if "투자설명서" in g["report_nm"]]
        f = fs[-1]
        name = f["corp_name"]
        p = prev.get(corp_code, {})
        need_docs = p.get("rcept_no") != f["rcept_no"] or bool(prosp and p.get("prosp_no") != prosp[-1]["rcept_no"])
        if need_docs and budget_sec and time.time() - t0 > budget_sec:
            return (p or None), True  # 시간 초과: 다음 실행에서 이어서
        try:
            info = equity_info(corp_code, fs[0]["rcept_dt"])
        except Exception as e:
            info = {"error": str(e)}
        if info.get("method") and not is_new_listing(info["method"], ""):
            return None, False  # 상장사 유상증자(주주배정·제3자배정 등) 제외
        parsed = {}
        if need_docs:
            # 최종 투자설명서(수요예측 결과 포함) → 최신 신고서 → 직전 전체 신고서 순서로 빈 값을 채운다
            full = [g for g in fs[:-1] if "발행조건확정" not in g["report_nm"]][-1:]
            listing_checked = bool(info.get("method"))
            for g in prosp[-1:] + [f] + full:
                try:
                    text = document_text(g["rcept_no"])
                    if not listing_checked:
                        if not is_new_listing(None, text[:300000]):
                            return None, False
                        listing_checked = True
                    got = parse_all(text)
                except Exception as e:
                    got = {"parseError": str(e)}
                for k, v in got.items():
                    if v is not None and parsed.get(k) is None:
                        parsed[k] = v
                if all(parsed.get(k) is not None for k in ("offerPrice", "lockup", "float", "instComp", "bandHigh")):
                    break  # 필요한 값이 다 모이면 나머지 문서는 안 읽는다
        sub_start, sub_end = parse_period(info.get("subPeriod") or parsed.get("subPeriod"))
        item = dict(p)  # 이전 값 유지 후 덮어쓰기
        item.update({
            "id": corp_code,
            "name": name,
            "isSpac": bool(re.search(r"스팩|기업인수목적", name)),
            "isReit": "위탁관리부동산투자회사" in name or "리츠" in name,
            "rcept_no": f["rcept_no"],
            "prosp_no": prosp[-1]["rcept_no"] if prosp else None,
            "dartUrl": f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={f['rcept_no']}",
            "underwriters": info.get("underwriters") or parsed.get("underwriters") or p.get("underwriters") or [],
            "subStart": sub_start or p.get("subStart"),
            "subEnd": sub_end or p.get("subEnd"),
        })
        for k, v in parsed.items():
            if v is not None and k not in ("underwriters", "subPeriod", "parseError", "listDate"):
                item[k] = v
        # 본문에서 찾은 상장일은 엉뚱한 날짜가 많아 청약 마감 뒤 60일 안일 때만 믿는다
        ld = parsed.get("listDate")
        if ld and item.get("subEnd") and item["subEnd"] < ld <= (date.fromisoformat(item["subEnd"]) + timedelta(days=60)).isoformat():
            item["listDate"] = ld
        if not item.get("offerPrice") and info.get("offerPriceRaw"):
            item["offerPrice"] = info["offerPriceRaw"]
        if item.get("isSpac") and not item.get("offerPrice"):
            item["offerPrice"] = 2000
        if item.get("subEnd"):
            y, m, d = map(int, item["subEnd"].split("-"))
            item["refund"] = add_biz_days(date(y, m, d), 2, hol).isoformat()
        return item, False

    # 공시 본문 내려받기가 느려서 여러 회사를 동시에 처리 (DART 한도 분당 1,000건 안쪽)
    from concurrent.futures import ThreadPoolExecutor
    items = []
    with ThreadPoolExecutor(max_workers=int(os.environ.get("DART_WORKERS", "6"))) as ex:
        for item, deferred in ex.map(lambda kv: handle(*kv), list(by_corp.items())):
            pending += deferred
            if item:
                items.append(item)

    # 청약 끝난 지 60일 넘은 건 정리
    cutoff = (today_kst() - timedelta(days=60)).isoformat()
    if not keep_old:
        items = [i for i in items if (i.get("subEnd") or "9999") >= cutoff]
    items.sort(key=lambda i: i.get("subStart") or "9999")
    if pending:
        print(f"시간 제한으로 {pending}개 회사는 다음 실행에서 이어서 처리")
    collect.pending = pending
    return items


if __name__ == "__main__":
    from common import now_kst_str
    its = collect()
    save("ipos.json", {"updated": now_kst_str(), "items": its})
    print(f"공모주 {len(its)}건 저장")
