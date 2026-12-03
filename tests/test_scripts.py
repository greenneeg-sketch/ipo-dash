import json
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

_FX = json.load(open(os.path.join(os.path.dirname(__file__), "fixtures_dart.json"), encoding="utf-8"))
# 실제 공시 문장 조각을 이어 붙인 본문 (일반사항 표 + 희망가 + 수요예측 + 확약 + 유통가능 + 최소청약)
DOC = " ".join([_FX["sched_table"], _FX["band_pre"], _FX["demand"], _FX["lockup"], _FX["float_table"],
                "최소청약주식수 : 10주"])



def test_parse_all():
    r = parse_all(DOC)
    assert (r["bandLow"], r["bandHigh"], r["offerPrice"]) == (13000, 16500, 16500)
    assert r["band"] == "상단"
    assert r["lockup"] == 1.78
    assert r["float"] == 25.46
    assert r["instComp"] == 933.57
    assert r["minShares"] == 10
    assert r["underwriters"] == ["한국투자증권"]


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
                 "rcept_no": "20261120000001", "rcept_dt": "20261120", "report_nm": "증권신고서(지분증권)"},
                {"corp_code": "001", "corp_name": "테스트로보틱스", "corp_cls": "E", "stock_code": "",
                 "rcept_no": "20261201000009", "rcept_dt": "20261201",
                 "report_nm": "[발행조건확정]증권신고서(지분증권)"},  # 정정(최신)
                {"corp_code": "002", "corp_name": "상장사유증", "corp_cls": "K", "stock_code": "123456",
                 "rcept_no": "20261125000002", "rcept_dt": "20261125", "report_nm": "증권신고서(지분증권)"},
                {"corp_code": "003", "corp_name": "신한투자증권", "corp_cls": "E", "stock_code": "",
                 "rcept_no": "20261126000003", "rcept_dt": "20261126", "report_nm": "일괄신고추가서류(파생결합증권)"},
            ]}
        if path == "estkRs.json":
            if p["corp_code"] == "002":
                return {"status": "000", "group": [{"title": "증권의종류", "list": [{"slmthn": "주주배정후실권주일반공모"}]}]}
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
    assert it["lockup"] == 1.78 and not it["isSpac"]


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


# ---- 실제 DART 공시 문장으로 만든 회귀 테스트 ----
import json as _json  # noqa: E402
FX = _json.load(open(os.path.join(os.path.dirname(__file__), "fixtures_dart.json"), encoding="utf-8"))


def test_real_float_table():
    from parse_doc import parse_float_ratio
    assert parse_float_ratio(FX["float_table"]) == 25.46


def test_real_schedule_and_underwriter():
    from parse_doc import parse_sub_period, parse_underwriters
    assert cd.parse_period(parse_sub_period(FX["sched_table"])) == ("2026-12-07", "2026-12-08")
    assert parse_underwriters(FX["sched_table"]) == ["한국투자증권"]


def test_real_demand_competition():
    from parse_doc import parse_inst_comp
    assert parse_inst_comp(FX["demand"]) == 933.57


def test_real_lockup_total():
    from parse_doc import parse_lockup
    # 합계 수량 1,174,435,000 중 미확약 1,153,493,000 → 확약 1.78%
    assert parse_lockup(FX["lockup"]) == 1.78


def test_real_price_and_band():
    from parse_doc import parse_band, parse_offer_price
    assert parse_band(FX["band_pre"]) == (13000, 16500)
    assert parse_offer_price(FX["lockup"]) == 16500


def test_is_ipo_filing():
    assert cd.is_ipo_filing({"report_nm": "[발행조건확정]증권신고서(지분증권)", "corp_cls": "E"})
    assert not cd.is_ipo_filing({"report_nm": "일괄신고추가서류(파생결합증권-주가연계증권)", "corp_cls": "E"})
    assert not cd.is_ipo_filing({"report_nm": "소액공모공시서류(지분증권)", "corp_cls": "E"})


def test_history_uses_first_trading_day_when_listdate_missing(monkeypatch, tmp_path):
    import update_history as uh
    monkeypatch.setattr("common.DATA", str(tmp_path))
    monkeypatch.setattr(uh, "today_kst", lambda: date(2026, 12, 3))
    chart = ('<item data="20261110|30000|41000|29000|35000|100" />'
             '<item data="20261111|35000|36000|33000|34000|50" />')

    class R:
        text = chart

        def raise_for_status(self):
            pass

    monkeypatch.setattr(uh.S, "get", lambda *a, **k: R())
    ipos = [{"id": "1", "name": "A", "subStart": "2026-10-30", "subEnd": "2026-10-31", "offerPrice": 20000, "lockup": 5.0}]
    assert uh.update(lambda cid: "123456", ipos=ipos) == 1
    h = json.load(open(tmp_path / "history.json", encoding="utf-8"))["items"][0]
    assert h["listDate"] == "2026-11-10" and h["openReturn"] == 50.0


def test_real_float_table_other_title():
    from parse_doc import parse_float_ratio
    assert parse_float_ratio(FX["float_table_v2"]) == 45.75


def test_price_not_taken_from_unrelated_sentence():
    from parse_doc import parse_offer_price
    assert parse_offer_price(FX["price_trap"]) is None
    assert parse_offer_price("1주당 확정공모가액을 16,500원으로 결정하였습니다") == 16500


def test_filing_filter_keeps_listed_ipos_and_prospectus():
    # 이미 상장한 회사(현재 코스닥)도 과거 공모 신고서는 남겨야 함
    assert cd.is_ipo_filing({"report_nm": "증권신고서(지분증권)", "corp_cls": "K", "stock_code": "123456"})
    assert cd.is_ipo_filing({"report_nm": "투자설명서", "corp_cls": "K"})
    assert not cd.is_ipo_filing({"report_nm": "투자설명서(일괄신고)", "corp_cls": "E"})


def test_new_listing_check():
    assert cd.is_new_listing("일반공모", "")
    assert not cd.is_new_listing("주주배정후실권주일반공모", "")
    assert cd.is_new_listing(None, "상장을 위한 공모여부 인수 예 코스닥시장 신규상장 인수(주선)인")
    assert not cd.is_new_listing(None, "추가상장 예정")


def test_history_ignores_listdate_before_subscription(monkeypatch, tmp_path):
    import update_history as uh
    monkeypatch.setattr("common.DATA", str(tmp_path))
    monkeypatch.setattr(uh, "today_kst", lambda: date(2026, 12, 3))

    class R:
        text = '<item data="20261110|30000|41000|29000|35000|100" />'

        def raise_for_status(self):
            pass

    monkeypatch.setattr(uh.S, "get", lambda *a, **k: R())
    ipos = [{"id": "1", "name": "A", "subEnd": "2026-11-04", "listDate": "2023-06-26", "offerPrice": 20000}]
    assert uh.update(lambda cid: "123456", ipos=ipos) == 1
