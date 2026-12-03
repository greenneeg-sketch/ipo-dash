import os
import sys
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import calibrate as cal  # noqa: E402
import collect_coins as cc  # noqa: E402
import collect_dart as cd  # noqa: E402
import make_ics  # noqa: E402
import notify  # noqa: E402
from common import add_biz_days  # noqa: E402
from parse_doc import parse_all, strip_xml  # noqa: E402

DOC = strip_xml("""
<P>공모희망가액은 18,000원 ~ 21,000원 입니다.</P>
<P>확정공모가액 : 23,000원</P>
<SECTION>수요예측 결과 <TABLE><TR><TD>경쟁률</TD><TD>1,032.45 : 1</TD></TR>
<TR><TD>미확약</TD><TD>1,234,000</TD><TD>18.30%</TD></TR></TABLE></SECTION>
<P>상장일 유통가능 주식수 3,210,000주 (상장예정주식수 대비 24.75%)</P>
<P>상장예정일 : 2026년 12월 18일</P>
<P>최소청약주식수 : 10주</P>
""")


def test_parse_all():
    r = parse_all(DOC)
    assert (r["bandLow"], r["bandHigh"], r["offerPrice"]) == (18000, 21000, 23000)
    assert r["band"] == "상단초과"
    assert r["lockup"] == 81.7
    assert r["float"] == 24.75
    assert r["instComp"] == 1032.45
    assert r["listDate"] == "2026-12-18"
    assert r["minShares"] == 10


def test_parse_missing_is_none():
    r = parse_all("아무 내용 없음")
    assert all(v is None for v in r.values())


def test_period_and_refund():
    assert cd.parse_period("2026년 12월 08일 ~ 2026년 12월 09일") == ("2026-12-08", "2026-12-09")
    assert cd.parse_period("2026.12.08 ~ 2026.12.09") == ("2026-12-08", "2026-12-09")
    assert add_biz_days(date(2026, 12, 24), 2, {"2026-12-25"}) == date(2026, 12, 29)


def test_collect_flow(monkeypatch, tmp_path):
    monkeypatch.setattr(cd, "KEY", "x")
    monkeypatch.setattr("common.DATA", str(tmp_path))
    monkeypatch.setattr(cd, "today_kst", lambda: date(2026, 12, 3))

    def fake_get(path, **p):
        if path == "list.json":
            return {"status": "000", "total_page": 1, "list": [
                {"corp_code": "001", "corp_name": "테스트로보틱스", "corp_cls": "E", "stock_code": "",
                 "rcept_no": "20261120000001", "rcept_dt": "20261120"},
                {"corp_code": "001", "corp_name": "테스트로보틱스", "corp_cls": "E", "stock_code": "",
                 "rcept_no": "20261201000009", "rcept_dt": "20261201"},  # 정정(최신)
                {"corp_code": "002", "corp_name": "상장사유증", "corp_cls": "K", "stock_code": "123456",
                 "rcept_no": "20261125000002", "rcept_dt": "20261125"},
            ]}
        if path == "estkRs.json":
            return {"status": "000", "group": [
                {"title": "일반사항", "list": [{"sbd": "2026년 12월 08일 ~ 2026년 12월 09일", "pymd": "2026년 12월 11일"}]},
                {"title": "증권의종류", "list": [{"slprc": "23,000", "slmthn": "일반공모", "stkcnt": "1,000,000"}]},
                {"title": "인수인정보", "list": [{"actnmn": "NH투자증권"}, {"actnmn": "한국투자증권"}]},
            ]}
        raise AssertionError(path)

    monkeypatch.setattr(cd, "get_json", fake_get)
    monkeypatch.setattr(cd, "document_text", lambda r: DOC)
    items = cd.collect()
    assert len(items) == 1
    it = items[0]
    assert it["rcept_no"] == "20261201000009"
    assert it["subStart"] == "2026-12-08" and it["refund"] == "2026-12-11"
    assert it["underwriters"] == ["NH투자증권", "한국투자증권"]
    assert it["lockup"] == 81.7 and not it["isSpac"]


def test_calibrate_prefers_predictive_feature():
    items = []
    for i in range(60):
        items.append({"lockup": i, "float": 30, "instComp": (i * 37) % 11, "band": "상단", "openReturn": i * 2.0})
    r = cal.calibrate(items)
    w = r["weights"]
    assert abs(sum(w.values()) - 1) < 0.01
    assert w["lockup"] > cal.PRIOR["lockup"]


def test_calibrate_small_sample_stays_near_prior():
    r = cal.calibrate([{"lockup": 1, "openReturn": 5}])
    assert r["weights"]["lockup"] == cal.PRIOR["lockup"]


def test_coin_filter():
    assert cc.keep("[이벤트] XYZ 에어드랍 최대 2만원 지급")
    assert not cc.keep("[이벤트] 500원 지급")
    assert not cc.keep("[안내] XYZ 이벤트 당첨자 안내")
    assert not cc.keep("[점검] 서버 점검")
    assert cc.reward_won("총 1,000만원 상당") == 10000000


def test_ics():
    s = make_ics.build([{"id": "1", "name": "테스트", "subStart": "2026-12-08", "subEnd": "2026-12-09",
                         "refund": "2026-12-11", "listDate": "2026-12-18", "underwriters": ["NH"]}], {"1": "참여"})
    assert "SUMMARY:[참여] 청약 테스트" in s
    assert "DTSTART;TZID=Asia/Seoul:20261218T085500" in s
    assert "TRIGGER:PT39H" in s  # 마감일 15시
    assert s.count("BEGIN:VEVENT") == 3


def test_notify_dedup_and_regrade():
    ipos = [{"id": "1", "name": "A", "subStart": "2026-12-08", "subEnd": "2026-12-09", "underwriters": []}]
    coins = [{"id": "upbit-1", "exchange": "업비트", "title": "퀴즈", "url": "u", "urgent": True}]
    m1, seen = notify.messages(ipos, {"1": "보통"}, coins, [])
    assert len(m1) == 2
    m2, seen = notify.messages(ipos, {"1": "보통"}, coins, seen)
    assert m2 == []
    m3, _ = notify.messages(ipos, {"1": "참여"}, coins, seen)
    assert len(m3) == 1 and "[참여]" in m3[0]


def test_list_filings_chunks_by_3_months(monkeypatch):
    calls = []
    monkeypatch.setattr(cd, "today_kst", lambda: date(2026, 12, 3))
    monkeypatch.setattr(cd, "get_json", lambda path, **p: calls.append((p["bgn_de"], p["end_de"])) or {"list": [], "total_page": 1})
    cd.list_filings(200)
    assert len(calls) == 3
    for b, e in calls:
        assert (date(int(e[:4]), int(e[4:6]), int(e[6:])) - date(int(b[:4]), int(b[4:6]), int(b[6:]))).days <= 89
