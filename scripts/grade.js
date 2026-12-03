// 서버(Actions)에서 대시보드와 같은 로직으로 판정해 data/grades.json 저장 → 캘린더·텔레그램에 사용
const fs = require('fs');
const path = require('path');
const L = require('../logic.js');

const data = path.join(__dirname, '..', 'data');
const read = (f, d) => { try { return JSON.parse(fs.readFileSync(path.join(data, f), 'utf8')); } catch { return d; } };

const ipos = read('ipos.json', { items: [] }).items;
const manual = read('manual.json', {});
const hist = read('history.json', { items: [] }).items;
const weights = (read('weights.json', {}).weights) || L.DEFAULT_WEIGHTS;

const grades = {};
for (const i of ipos) {
  const merged = Object.assign({}, i, manual[i.id] || {});
  grades[i.id] = L.scoreIpo(merged, hist, weights).grade;
}
fs.writeFileSync(path.join(data, 'grades.json'), JSON.stringify(grades, null, 1));
console.log('판정', Object.keys(grades).length, '건');
