"""DART 증권신고서 본문에서 판정에 필요한 숫자를 뽑아낸다.

공시 서식은 회사·주관사마다 조금씩 달라서 100% 맞출 수는 없다.
못 찾은 값은 None으로 두고, 대시보드에서 직접 입력하게 한다.
"""
import re

NUM = r"([\d,]+(?:\.\d+)?)"


def _num(s):
    try:
        return float(s.replace(",", ""))
    except (ValueError, AttributeError):
        return None


def strip_xml(xml: str) -> str:
    text = re.sub(r"<[^>]+>", " ", xml)
    text = re.sub(r"&nbsp;|&#160;", " ", text)
    text = text.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    return re.sub(r"\s+", " ", text)


def _first(patterns, text, flags=0):
    for p in patterns:
        m = re.search(p, text, flags)
        if m:
            return m
    return None


def parse_band(text):
    m = _first([
        r"(?:공모\s*희망\s*가액|희망\s*공모\s*가액|공모희망가|희망공모가)[^0-9]{0,40}" + NUM + r"\s*원?\s*[~∼～\-]\s*" + NUM + r"\s*원",
    ], text)
    if not m:
        return None, None
    lo, hi = _num(m.group(1)), _num(m.group(2))
    if lo and hi and lo <= hi:
        return lo, hi
    return None, None


def parse_offer_price(text):
    m = _first([
        r"확정\s*공모\s*가(?:액)?[^0-9]{0,30}" + NUM + r"\s*원",
        r"공모\s*가액\s*(?:은|을)?\s*(?:금|1주당)?\s*" + NUM + r"\s*원\s*으?로\s*(?:확정|결정)",
    ], text)
    return _num(m.group(1)) if m else None


def band_position(price, lo, hi):
    if not (price and lo and hi):
        return None
    if price > hi:
        return "상단초과"
    if price == hi:
        return "상단"
    if price == lo:
        return "하단"
    if price < lo:
        return "하단미만"
    return "밴드내"


def parse_lockup(text):
    """의무보유확약 비율(%). 명시 문구 → '미확약' 비율로 역산 순서로 시도"""
    m = _first([
        r"의무\s*보유\s*확약\s*(?:비율|비중)[^0-9%]{0,40}" + NUM + r"\s*%",
        r"확약\s*비율[^0-9%]{0,30}" + NUM + r"\s*%",
    ], text)
    if m:
        v = _num(m.group(1))
        if v is not None and 0 <= v <= 100:
            return v
    # 수요예측 결과 표: ... 미확약 [수량] [비율]% ...
    seg = _section(text, "수요예측", 20000)
    m = re.search(r"미\s*확약[^%]{0,80}?" + NUM + r"\s*%", seg)
    if m:
        v = _num(m.group(1))
        if v is not None and 0 <= v <= 100:
            return round(100 - v, 2)
    return None


def parse_float_ratio(text):
    m = _first([
        r"유통\s*가능\s*(?:주식|물량)[^%]{0,300}?" + NUM + r"\s*%",
        r"상장\s*(?:일|직후)\s*유통\s*가능[^%]{0,300}?" + NUM + r"\s*%",
    ], text)
    if m:
        v = _num(m.group(1))
        if v is not None and 0 < v <= 100:
            return v
    return None


def parse_inst_comp(text):
    seg = _section(text, "수요예측", 20000) or text
    m = re.search(r"경\s*쟁\s*률[^0-9]{0,30}" + NUM + r"\s*(?::|대)\s*1", seg)
    if m:
        v = _num(m.group(1))
        if v is not None and 1 <= v <= 5000:
            return v
    return None


def parse_listing_date(text):
    m = re.search(r"상장\s*예정\s*일[^0-9]{0,30}(20\d{2})\s*[.년\-/]\s*(\d{1,2})\s*[.월\-/]\s*(\d{1,2})", text)
    if m:
        y, mo, d = m.groups()
        return f"{y}-{int(mo):02d}-{int(d):02d}"
    return None


def parse_min_shares(text):
    m = re.search(r"최소\s*청약\s*(?:주식\s*수|수량|주수)[^0-9]{0,30}" + NUM + r"\s*주", text)
    if m:
        v = _num(m.group(1))
        if v and 1 <= v <= 1000:
            return int(v)
    return None


def parse_sub_period(text):
    m = re.search(r"청\s*약\s*(?:기\s*일|일\s*정|기\s*간)[^0-9]{0,20}(20\d{2}\s*[.년\-]\s*\d{1,2}\s*[.월\-]\s*\d{1,2}\s*일?)"
                  r"\s*[~∼～\-]\s*((?:20\d{2}\s*[.년\-]\s*)?\d{1,2}\s*[.월\-]\s*\d{1,2})", text)
    if not m:
        return None
    a, b = m.group(1), m.group(2)
    if not re.match(r"20\d{2}", b):
        b = re.match(r"20\d{2}", a).group(0) + "년 " + b
    return a + " ~ " + b


def _section(text, keyword, length):
    i = text.find(keyword)
    return text[i:i + length] if i >= 0 else ""


def parse_all(text):
    lo, hi = parse_band(text)
    price = parse_offer_price(text)
    return {
        "bandLow": lo,
        "bandHigh": hi,
        "offerPrice": price,
        "band": band_position(price, lo, hi),
        "lockup": parse_lockup(text),
        "float": parse_float_ratio(text),
        "instComp": parse_inst_comp(text),
        "listDate": parse_listing_date(text),
        "minShares": parse_min_shares(text),
        "subPeriod": parse_sub_period(text),
    }
