// Offline tests for gas/Code.gs: loads the script with in-memory stubs for
// SpreadsheetApp / PropertiesService / LockService / Utilities / ContentService.
// Run:  node tools/test_gas.mjs
import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';

const src = fs.readFileSync(new URL('../gas/Code.gs', import.meta.url), 'utf8');

function makeSheet(name) {
  const data = [];
  const sheet = {
    name,
    data,
    getLastRow: () => data.length,
    getLastColumn: () => (data[0] ? data[0].length : 0),
    getMaxRows: () => 1000,
    getDataRange: () => ({ getValues: () => data.map(r => r.slice()) }),
    getRange: (r, c, nr = 1, nc = 1) => ({
      setValues(vals) {
        for (let i = 0; i < nr; i++) {
          data[r - 1 + i] = data[r - 1 + i] || [];
          for (let j = 0; j < nc; j++) data[r - 1 + i][c - 1 + j] = vals[i][j];
        }
        return this;
      },
      setValue(v) { data[r - 1] = data[r - 1] || []; data[r - 1][c - 1] = v; return this; },
      getValues() {
        const out = [];
        for (let i = 0; i < nr; i++) out.push(Array.from({ length: nc }, (_, j) => (data[r - 1 + i] || [])[c - 1 + j] ?? ''));
        return out;
      },
      setNumberFormat() { return this; },
      setFontWeight() { return this; },
      setBackground() { return this; },
    }),
    setFrozenRows() {},
  };
  return sheet;
}

const sheets = {};
const props = {};
const ss = {
  getSheetByName: n => sheets[n] || null,
  insertSheet: n => (sheets[n] = makeSheet(n)),
};
let fakeToday = '2026-11-27';
const ctx = {
  console,
  SpreadsheetApp: { getActiveSpreadsheet: () => ss, openById: () => ss },
  PropertiesService: { getScriptProperties: () => ({ getProperty: k => props[k] ?? null, setProperty: (k, v) => { props[k] = v; } }) },
  LockService: { getScriptLock: () => ({ tryLock: () => true, releaseLock() {} }) },
  Utilities: {
    getUuid: () => '12345678-aaaa-bbbb-cccc-1234567890ab',
    formatDate: (d, tz, fmt) => (fmt === 'yyyy-MM-dd' ? fakeToday : fakeToday + 'T09:00:00+08:00'),
  },
  ContentService: { MimeType: { JSON: 'json' }, createTextOutput: s => ({ setMimeType: () => JSON.parse(s) }) },
  Logger: { log() {} },
  UrlFetchApp: { fetch: () => { throw new Error('no network in tests'); } },
};
vm.createContext(ctx);
vm.runInContext(src, ctx);

const post = body => ctx.doPost({ postData: { contents: JSON.stringify({ token: props.API_TOKEN, ...body }) } });
const get = p => ctx.doGet({ parameter: p });

// --- scheduler ---
let s = {};
const seq = [2, 2, 2, 0, 2, 3].map(g => (s = ctx.nextSchedule_(s, g, '2026-11-27')));
assert.deepEqual(seq.map(x => x.interval), [1, 6, 15, 1, 1, 8]);
assert.equal(seq[3].lapses, 1);
assert.equal(ctx.nextSchedule_({ interval: 300, ease: 2.5, reps: 5 }, 3, '2026-11-27').interval, 365);
assert.equal(ctx.addDays_('2026-12-30', 3), '2027-01-02');

// --- setup + auth ---
ctx.setup();
assert.ok(props.API_TOKEN);
assert.deepEqual(sheets.Words.data[0].slice(0, 3), ['id', 'word', 'meaning_zh']);
assert.equal(ctx.doPost({ postData: { contents: '{"action":"review","token":"bad"}' } }).code, 401);

// --- upsert ---
let r = post({ action: 'upsertWords', words: [
  { word: 'gross margin', meaning_zh: '毛利率', category: 'fin', first_seen: '2026-11-01', last_seen: '2026-11-03', freq: 2 },
  { word: 'tariff', meaning_zh: '關稅', first_seen: '2026-11-25', last_seen: '2026-11-27', freq: 1, context_en: 'A 200% tariff.' },
] });
assert.equal(r.ok, true); assert.equal(r.added, 2);
sheets.Words.data[1][2] = '毛利率（手改）'; // a hand edit in the sheet must survive re-import
r = post({ action: 'upsertWords', words: [{ word: 'Gross  Margin', meaning_zh: 'X', first_seen: '2026-10-01', last_seen: '2026-11-20', freq: 5 }] });
assert.equal(r.added, 0); assert.equal(r.updated, 1);
let words = get({ action: 'words' }).words;
const gm = words.find(w => w.id === 'gross margin');
assert.equal(gm.meaning_zh, '毛利率（手改）');
assert.equal(gm.first_seen, '2026-10-01'); assert.equal(gm.last_seen, '2026-11-20'); assert.equal(gm.freq, 5);

// --- due queue: both new, tariff first (newest news) ---
let q = get({ action: 'due' });
assert.deepEqual(q.new.map(w => w.id), ['tariff', 'gross margin']);
assert.equal(q.due.length, 0);

// --- reviews (with duplicate rid from an offline retry) ---
r = post({ action: 'review', reviews: [
  { id: 'tariff', grade: 2, ts: '2026-11-27T08:00:00Z', rid: 'r1' },
  { id: 'gross margin', grade: 0, ts: '2026-11-27T08:01:00Z', rid: 'r2' },
] });
assert.equal(r.applied, 2);
r = post({ action: 'review', reviews: [{ id: 'tariff', grade: 2, ts: '2026-11-27T08:00:00Z', rid: 'r1' }] });
assert.equal(r.applied, 0); assert.equal(r.skipped, 1);
assert.equal(sheets.Log.data.length, 3); // header + 2
assert.equal(post({ action: 'review', reviews: [{ id: 'nope', grade: 2 }] }).code, 404);
assert.equal(post({ action: 'review', reviews: [{ id: 'tariff', grade: 7 }] }).code, 400);

q = get({ action: 'due', newLimit: '2' });
assert.equal(q.counts.newToday, 2); assert.equal(q.counts.newRemaining, 0);
assert.equal(q.due.length, 0); // both due tomorrow

fakeToday = '2026-11-28';
q = get({ action: 'due' });
assert.deepEqual(q.due.map(w => w.id).sort(), ['gross margin', 'tariff']);
assert.equal(q.due[0].progress.ease < q.due[1].progress.ease || q.due[0].id === 'gross margin', true);

const st = get({ action: 'stats' });
assert.equal(st.total, 2); assert.equal(st.learned, 2); assert.equal(st.due, 2);

// --- AI path without key ---
assert.equal(post({ action: 'aiExamples', id: 'tariff' }).code, 501);

// --- auth + context refresh ---
assert.equal(post({ action: 'auth' }).ok, true);
r = post({ action: 'upsertWords', words: [{ word: 'tariff', context_en: 'Better sentence.', source: 'x#2' }] });
assert.equal(words.find(w => w.id === 'tariff').context_en, 'A 200% tariff.');
assert.equal(get({ action: 'words' }).words.find(w => w.id === 'tariff').context_en, 'A 200% tariff.'); // not overwritten
post({ action: 'upsertWords', words: [{ word: 'tariff', context_en: 'Better sentence.', source: 'x#2', context_refresh: true }] });
const tf = get({ action: 'words' }).words.find(w => w.id === 'tariff');
assert.equal(tf.context_en, 'Better sentence.'); assert.equal(tf.source, 'x#2');

// --- stars from the news site (old sheet without saved columns: ensureCols_ adds them) ---
sheets.Words.data[0] = sheets.Words.data[0].filter(h => h !== 'saved' && h !== 'saved_at');
sheets.Words.data.forEach((row, i) => { if (i) row.length = sheets.Words.data[0].length; });
assert.deepEqual(get({ action: 'saved' }).saved, []);
r = post({ action: 'saveWords', items: [
  { word: 'tariff', saved: true, ts: '2026-11-28T01:00:00.000Z' },
  { word: 'reshoring', meaning_zh: '製造回流', context_en: 'Reshoring is costly.', saved: true, ts: '2026-11-28T01:00:01.000Z' },
  { word: 'nothing', saved: false, ts: '2026-11-28T01:00:02.000Z' },
] });
assert.equal(r.ok, true); assert.equal(r.applied, 2); assert.equal(r.added, 1); assert.equal(r.skipped, 1);
assert.ok(sheets.Words.data[0].includes('saved') && sheets.Words.data[0].includes('saved_at'));
assert.deepEqual(r.saved.map(w => w.id).sort(), ['reshoring', 'tariff']);
words = get({ action: 'words' }).words;
assert.equal(words.find(w => w.id === 'reshoring').meaning_zh, '製造回流');
assert.equal(words.find(w => w.id === 'tariff').saved, true);
assert.equal(get({ action: 'due' }).new[0].id, 'reshoring'); // starred new words first
// an older unstar (offline device) loses to the newer star
r = post({ action: 'saveWords', items: [{ word: 'reshoring', saved: false, ts: '2026-11-28T00:59:00.000Z' }] });
assert.equal(r.skipped, 1);
// a newer unstar removes a star-only word from the deck; a vocab word stays active
post({ action: 'saveWords', items: [
  { word: 'reshoring', saved: false, ts: '2026-11-28T02:00:00.000Z' },
  { word: 'tariff', saved: false, ts: '2026-11-28T02:00:00.000Z' },
] });
words = get({ action: 'words' }).words;
assert.equal(words.find(w => w.id === 'reshoring'), undefined);
assert.equal(words.find(w => w.id === 'tariff').saved, false);
assert.equal(get({ action: 'saved' }).saved.find(w => w.id === 'reshoring').saved, false); // tombstone kept for merging
post({ action: 'saveWords', items: [{ word: 'Reshoring', saved: true, ts: '2026-11-28T03:00:00.000Z' }] });
assert.ok(get({ action: 'words' }).words.find(w => w.id === 'reshoring'));
assert.equal(post({ action: 'saveWords', items: [] }).code, 400);

console.log('all GAS tests passed');
