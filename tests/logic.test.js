const test = require('node:test');
const assert = require('node:assert');
const L = require('../logic.js');

test('오사육입: 책의 예시표와 일치', () => {
  const cases = [[0.51, 0], [0.61, 1], [0.91, 1], [1.3, 1], [1.6, 2], [2.1, 2], [0.59, 0], [2.6, 3]];
  for (const [x, want] of cases) assert.strictEqual(L.osaYukip(x), want, `${x}`);
});

test('가성비 최소 신청주수는 실제로 그 주수를 받는다', () => {
  const rate = 1640; // 비례 경쟁률
  for (let n = 1; n <= 3; n++) {
    const sh = L.minSharesFor(n, rate, 10);
    assert.strictEqual(L.propShares(sh, rate), n);
    assert.ok(L.propShares(sh - 10, rate) < n, `한 단계 적으면 ${n}주 미만이어야 함`);
  }
});

test('증거금은 공모가 절반 × 주수', () => {
  assert.strictEqual(L.minDeposit(10000, 20), 100000); // 책 예시
});

test('환불일: 청약 마감 2영업일 뒤, 주말·공휴일 건너뜀', () => {
  assert.strictEqual(L.addBizDays('2026-12-03', 2), '2026-12-07'); // 목 → 월
  assert.strictEqual(L.addBizDays('2026-12-23', 2, ['2026-12-25']), '2026-12-28');
});

test('자금 겹침: 환불 전 다음 청약이 시작되면 경고', () => {
  const plans = [
    { id: 'a', subStart: '2026-03-16', subEnd: '2026-03-17', refund: '2026-03-19', amount: 1000000 },
    { id: 'b', subStart: '2026-03-17', subEnd: '2026-03-18', refund: '2026-03-20', amount: 1000000 },
  ];
  const c = L.fundConflicts(plans, 1500000);
  assert.ok(c.some((x) => x.date === '2026-03-17' && x.over));
  assert.ok(!c.some((x) => x.date === '2026-03-19' && x.ids.includes('a')), '환불일엔 돈이 돌아옴');
});

test('점수: 확약 높고 유통 낮으면 참여, 반대면 패스', () => {
  const hist = [];
  for (let i = 0; i < 40; i++) hist.push({ lockup: 30 + i * 1.5, float: 20 + (i % 20), instComp: 300 + i * 20 });
  const good = L.scoreIpo({ lockup: 85, float: 18, instComp: 1100, band: '상단초과' }, hist);
  const bad = L.scoreIpo({ lockup: 32, float: 45, instComp: 320, band: '하단' }, hist);
  assert.strictEqual(good.grade, '참여');
  assert.strictEqual(bad.grade, '패스');
  assert.ok(good.score > bad.score);
});

test('점수: 확약 2% 미만은 무조건 패스, 스팩은 따로', () => {
  const hist = [{ lockup: 1, float: 40, instComp: 100 }, { lockup: 10, float: 30, instComp: 200 }];
  assert.strictEqual(L.scoreIpo({ lockup: 1.5, float: 10, instComp: 900, band: '상단초과' }, hist).grade, '패스');
  assert.strictEqual(L.scoreIpo({ isSpac: true }, hist).grade, '스팩');
});

test('점수: 수치가 하나도 없으면 정보부족', () => {
  assert.strictEqual(L.scoreIpo({}, []).grade, '정보부족');
});

test('계좌 2개 나눠넣기 비교', () => {
  const r = L.compareSplit(20000, 500, 20000000, 2, 10);
  assert.ok(r.split >= r.together - 1);
});

test('코인 공지 분류', () => {
  assert.ok(L.classifyCoin('[이벤트] ABC 에어드랍 최대 2만원').isEvent);
  assert.ok(!L.classifyCoin('[이벤트] 500원 지급').isEvent, '1천원 미만 제외');
  assert.ok(!L.classifyCoin('[점검] 서버 점검 안내').isEvent);
  assert.ok(L.classifyCoin('[퀴즈] 선착순 퀴즈 이벤트').urgent);
});

test('수요예측 전(확약·경쟁률 둘 다 없음)이면 판정 보류', () => {
  const hist = [{ lockup: 10, float: 30, instComp: 500 }, { lockup: 20, float: 20, instComp: 900 }];
  const r = L.scoreIpo({ float: 15, band: '상단' }, hist);
  assert.strictEqual(r.grade, '수요예측 전');
  assert.ok(r.score !== null, '참고 점수는 남김');
});
