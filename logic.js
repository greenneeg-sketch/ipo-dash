/* 공모주 대시보드 핵심 로직 — 브라우저와 Node(테스트)에서 함께 사용 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.IPOLogic = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  // 기본 가중치 (data/weights.json이 있으면 그 값으로 대체)
  const DEFAULT_WEIGHTS = { lockup: 0.35, float: 0.25, instComp: 0.25, band: 0.15 };
  const BAND_SCORE = { '상단초과': 1, '상단': 0.75, '밴드내': 0.5, '하단': 0.25, '하단미만': 0 };

  // ---------- 날짜 ----------
  function parseDate(s) {
    if (!s) return null;
    const [y, m, d] = String(s).slice(0, 10).split('-').map(Number);
    return new Date(Date.UTC(y, m - 1, d));
  }
  function fmt(d) { return d.toISOString().slice(0, 10); }
  function isBizDay(d, holidays) {
    const w = d.getUTCDay();
    return w !== 0 && w !== 6 && !(holidays || []).includes(fmt(d));
  }
  // 청약 마감일로부터 n영업일 뒤 (기본 2영업일 = 환불일)
  function addBizDays(dateStr, n, holidays) {
    const d = parseDate(dateStr);
    let left = n;
    while (left > 0) {
      d.setUTCDate(d.getUTCDate() + 1);
      if (isBizDay(d, holidays)) left--;
    }
    return fmt(d);
  }

  // ---------- 점수 ----------
  // 값 v가 참조 분포 ref 안에서 몇 분위인지 (0~1). higherBetter=false면 뒤집음
  function percentile(v, ref, higherBetter) {
    const xs = ref.filter((x) => typeof x === 'number' && isFinite(x));
    if (!xs.length) return null;
    let below = 0, equal = 0;
    for (const x of xs) { if (x < v) below++; else if (x === v) equal++; }
    const p = (below + equal / 2) / xs.length;
    return higherBetter ? p : 1 - p;
  }

  // ipo: {lockup, float, instComp, band, isSpac}, history: 과거 공모주 배열
  function scoreIpo(ipo, history, weights) {
    const w = Object.assign({}, DEFAULT_WEIGHTS, weights || {});
    if (ipo.isSpac) {
      return { score: null, grade: '스팩', parts: {}, missing: [], note: '공모가 2,000원 지지 구조라 손실 위험이 낮음. 균등 참여 무난.' };
    }
    const hist = (history || []).filter((h) => !h.isSpac);
    const parts = {};
    const missing = [];
    const feats = [
      ['lockup', true, '의무보유확약'],
      ['float', false, '유통가능비율'],
      ['instComp', true, '기관 경쟁률'],
    ];
    for (const [k, hb, label] of feats) {
      const v = ipo[k];
      if (typeof v !== 'number' || !isFinite(v)) { missing.push(label); continue; }
      const p = percentile(v, hist.map((h) => h[k]), hb);
      if (p === null) { missing.push(label + '(비교 데이터 없음)'); continue; }
      parts[k] = p;
    }
    if (ipo.band && ipo.band in BAND_SCORE) parts.band = BAND_SCORE[ipo.band];
    else missing.push('밴드 위치');

    let sw = 0, s = 0;
    for (const k of Object.keys(parts)) { s += parts[k] * (w[k] || 0); sw += (w[k] || 0); }
    if (sw === 0) return { score: null, grade: '정보부족', parts, missing, note: '판정에 필요한 수치가 아직 없음' };
    const score = Math.round((s / sw) * 100);
    let grade = score >= 65 ? '참여' : score >= 40 ? '보통' : '패스';
    // 책의 안전장치: 확약이 너무 낮거나 유통비율이 너무 높으면 패스
    let note = '';
    if (typeof ipo.lockup === 'number' && ipo.lockup < 2) { grade = '패스'; note = '확약 2% 미만'; }
    if (typeof ipo.float === 'number' && ipo.float > 50) { grade = '패스'; note = '유통가능비율 50% 초과'; }
    // 확약·기관경쟁률은 수요예측이 끝나야 나온다. 둘 다 없으면 판정을 미룬다
    if (!('lockup' in parts) && !('instComp' in parts) && grade !== '패스') {
      grade = '수요예측 전';
      note = (note ? note + ' · ' : '') + '수요예측 결과가 나오면 다시 판정해요. 점수는 유통·밴드만 본 참고값';
    } else if (missing.length >= 2 && grade !== '패스') note = (note ? note + ' · ' : '') + '수치 일부 없음, 참고만';
    return { score, grade, parts, missing, note };
  }

  // ---------- 균등 ----------
  function minDeposit(offerPrice, minShares) {
    // 증거금율 50%
    return Math.ceil((offerPrice * (minShares || 10)) / 2);
  }

  // ---------- 비례 (오사육입) ----------
  // 소수 첫째 자리가 6 이상이면 올림 (책 기준)
  function osaYukip(x) {
    const base = Math.floor(x + 1e-9);
    const firstDecimal = Math.floor((x - base) * 10 + 1e-9);
    return base + (firstDecimal >= 6 ? 1 : 0);
  }
  // 신청주수 / 비례경쟁률 = 비례 배정 수량(소수)
  function propShares(appliedShares, propCompRate) {
    if (!(propCompRate > 0)) return 0;
    return osaYukip(appliedShares / propCompRate);
  }
  // n주를 받기 위한 최소 신청주수 (청약 단위 step주)
  function minSharesFor(n, propCompRate, step) {
    step = step || 10;
    // 필요한 소수값: n-1+0.6 (n>=1)
    const need = (n - 1 + 0.6) * propCompRate;
    return Math.ceil(need / step - 1e-9) * step;
  }
  // 가성비 구간표: 1~maxN주 각각 필요한 신청주수와 증거금
  function sweetSpots(offerPrice, propCompRate, maxN, step) {
    const out = [];
    for (let n = 1; n <= (maxN || 3); n++) {
      const sh = minSharesFor(n, propCompRate, step);
      out.push({ shares: n, applyShares: sh, deposit: Math.ceil((sh * offerPrice) / 2) });
    }
    return out;
  }
  // 증거금 budget을 계좌 수만큼 나눠 넣을 때 받는 비례 주수 비교
  function compareSplit(offerPrice, propCompRate, budget, accounts, step) {
    step = step || 10;
    const sharesFor = (money) => {
      const applied = Math.floor((money * 2) / offerPrice / step) * step;
      return propShares(applied, propCompRate);
    };
    const together = sharesFor(budget);
    const each = sharesFor(budget / accounts);
    return { together, split: each * accounts, perAccount: each };
  }

  // ---------- 자금 겹침 ----------
  // plans: [{id, name, subStart, subEnd, refund, amount}]  amount=계좌 전체 투입액
  // 각 날짜별로 묶여 있는 돈을 합산해 cash를 넘는 날을 찾음
  function fundConflicts(plans, cash) {
    const days = {};
    for (const p of plans) {
      if (!p.subStart || !p.refund) continue;
      const d = parseDate(p.subStart), end = parseDate(p.refund);
      while (d < end) { // 환불일 당일엔 돈이 돌아오므로 제외
        const k = fmt(d);
        (days[k] = days[k] || []).push(p);
        d.setUTCDate(d.getUTCDate() + 1);
      }
    }
    const out = [];
    for (const k of Object.keys(days).sort()) {
      const list = days[k];
      const total = list.reduce((a, p) => a + (p.amount || 0), 0);
      if (list.length > 1 || total > cash) out.push({ date: k, total, over: total > cash, ids: list.map((p) => p.id) });
    }
    return out;
  }

  // ---------- 코인 이벤트 필터 ----------
  const EVENT_RE = /(에어드랍|에어드롭|이벤트|퀴즈|리워드|프로모션|증정|지급|캠페인)/;
  const URGENT_RE = /(선착순|퀴즈)/;
  function parseRewardWon(title) {
    const m = String(title).replace(/,/g, '').match(/(\d+(?:\.\d+)?)\s*(만)?\s*원/);
    if (!m) return null;
    return Math.round(parseFloat(m[1]) * (m[2] ? 10000 : 1));
  }
  function classifyCoin(title) {
    const isEvent = EVENT_RE.test(title);
    const won = parseRewardWon(title);
    return { isEvent: isEvent && !(won !== null && won < 1000), urgent: URGENT_RE.test(title), rewardWon: won };
  }

  return {
    DEFAULT_WEIGHTS, BAND_SCORE, addBizDays, percentile, scoreIpo, minDeposit,
    osaYukip, propShares, minSharesFor, sweetSpots, compareSplit, fundConflicts,
    classifyCoin, parseRewardWon,
  };
});
