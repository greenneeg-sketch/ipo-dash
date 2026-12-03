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
        # '확정공모가액인 16,500원', '확정공모가액을 16,500원으로 결정' — 사이에 다른 말이 끼면 안 됨
        r"확정\s*공모\s*가(?:액)?\s*(?:은|을|인|는|:)?\s*(?:1\s*주당|주당|금)?\s*" + NUM + r"\s*원",
        r"공모\s*가액\s*(?:은|을)?\s*(?:금|1\s*주당)?\s*" + NUM + r"\s*원\s*으?로\s*(?:확정|결정)",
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


def _row_tokens(seg, label_pos):
    """표 한 줄: 라벨 뒤 숫자·'-' 토큰들 (다음 글자 라벨 전까지)"""
    out = []
    for tok in seg[label_pos:].split()[1:]:
        if re.fullmatch(r"[\d,]+(?:\.\d+)?%?|-", tok):
            out.append(tok)
        elif out:
            break
    return out


def parse_lockup(text):
    """수요예측 '의무보유확약기간별 참여내역' 표의 합계 열: 확약 = 1 - 미확약 수량 / 합계 수량"""
    i = text.rfind("의무보유확약기간별")
    if i < 0:
        return None
    end = text.find("(라)", i)
    seg = text[i:end if end > 0 else i + 6000]
    mi = [m.start() for m in re.finditer(r"미\s*확약", seg)]
    if not mi:
        return None
    last = mi[-1]
    tot = [m.start() for m in re.finditer(r"합\s*계", seg) if m.start() > last]
    if not tot:
        return None
    a, b = _row_tokens(seg, last), _row_tokens(seg[tot[0]:].replace("합 계", "합계"), 0)
    if len(a) < 2 or len(b) < 2:
        return None
    q_mi, q_tot = _num(a[-2]), _num(b[-2])
    if not q_tot or q_mi is None or q_mi > q_tot:
        return None
    return round(100 * (1 - q_mi / q_tot), 2)

def parse_float_ratio(text):
    """[상장 이후 유통가능물량] 표의 합계 줄: 공모전·공모후·매각제한·유통가능 순서의 4번째 지분율"""
    # 표 제목이 회사마다 다름: [상장 이후 유통가능물량], [상장 후 유통제한 및 유통가능주식수 현황] 등
    starts = [m.start() for m in re.finditer(r"\[[^\]]{0,40}유통\s*가능[^\]]{0,40}\]", text)]
    if not starts:
        return None
    for st in reversed(starts):  # 정정 후 표가 뒤에 오므로 뒤에서부터, 합계 줄이 있는 표를 찾는다
        m = re.search(r"합\s*계(?:\s+[\d,]+\s+[\d.]+%){3}\s+[\d,]+\s+([\d.]+)%", text[st:st + 15000])
        if m:
            v = _num(m.group(1))
            if v is not None and 0 < v <= 100:
                return v
    return None

def parse_inst_comp(text):
    """수요예측 참여 내역 표의 '경쟁률' 줄 마지막 값(합계)"""
    i = text.rfind("수요예측 참여 내역")
    if i < 0:
        i = text.rfind("수요예측 결과")
    if i < 0:
        return None
    m = re.search(r"경\s*쟁\s*률((?:\s+(?:[\d,]+(?:\.\d+)?|-))+)", text[i:i + 3000])
    if not m:
        return None
    nums = [t for t in m.group(1).split() if t != "-"]
    v = _num(nums[-1]) if nums else None
    return v if v is not None and 1 <= v <= 10000 else None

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
    D = r"20\d{2}\s*[.년\-]\s*\d{1,2}\s*[.월\-]\s*\d{1,2}\s*일?"
    D2 = r"(?:20\d{2}\s*[.년\-]\s*)?\d{1,2}\s*[.월\-]\s*\d{1,2}"
    for pat in [r"일반청약자\s*청약일\s*:\s*(" + D + r")\s*[~∼～\-]\s*(" + D2 + ")",
                r"청\s*약\s*(?:기\s*일|일\s*정|기\s*간)[^0-9]{0,70}(" + D + r")\s*[~∼～\-]\s*(" + D2 + ")"]:
        m = re.search(pat, text)
        if m:
            a, b = m.group(1), m.group(2)
            if not re.match(r"20\d{2}", b):
                b = re.match(r"20\d{2}", a).group(0) + "년 " + b
            return a + " ~ " + b
    return None


def parse_underwriters(text):
    """일반사항 표의 '인수인' 칸: 대표/공동 OO증권"""
    out = []
    for m in re.finditer(r"(?:대표|공동)\s*(?:주관회사)?\s*([가-힣A-Za-z]{2,12}(?:증권|금융투자))\s+보통주", text[:200000]):
        if m.group(1) not in out:
            out.append(m.group(1))
    return out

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
        "underwriters": parse_underwriters(text) or None,
    }
