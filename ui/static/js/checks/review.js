// review.js : the alerts of one check - a list to work through, and one alert with the payments around it.
import { h, icon, clear, num, table, chip, callout, snackbar } from '../ui.js';
import { get, post } from '../api.js';

// The same form as the reasons and the report, which are written in Python (cases.py, money).
export const money = (n) => n.toFixed(2).replace(/\B(?=(\d{3})+\.)/g, ' ');
export const moment = (at, timed) => (timed ? at.slice(0, 16).replace('T', ' ') : at.slice(0, 10));
// A line as stored: with several files, 20000014 is line 14 of file 2 (files.py, place).
export const place = (line) => (line < 1e7 ? num(line) : `file ${Math.floor(line / 1e7)}, line ${line % 1e7}`);
const DECIDED = { fraud: ['Fraud', 'bad', 'gpp_bad'], ok: ['False alarm', 'good', 'check_circle'] };
const FILTERS = [['open', 'To review'], ['fraud', 'Fraud'], ['ok', 'False alarms'], ['all', 'All']];
const SHOWN = 200;

export function review(check, changed) {
  const timed = check.summary.has_time;
  let filter = check.summary.open || !check.cases.length ? 'open' : 'all', chosen = null, loaded = null, saving = false;
  const bar = h('div', { class: 'segmented case-filter', role: 'group', 'aria-label': 'Show' });
  const list = h('div', { class: 'case-list' }), detail = h('div', { class: 'case-detail', 'aria-live': 'polite' });
  const shown = () => check.cases.filter((c) => filter === 'all' || (c.verdict || 'open') === filter);

  function drawList() {
    const count = (key) => (key === 'all' ? check.cases.length : check.cases.filter((c) => (c.verdict || 'open') === key).length);
    clear(bar, FILTERS.map(([key, label]) => h('button', { class: key === filter ? 'on' : '', 'aria-pressed': String(key === filter), onclick: () => { filter = key; chosen = null; draw(); } }, `${label} (${num(count(key))})`)));
    const cases = shown();
    clear(list, cases.slice(0, SHOWN).map((c) => h('button', { class: 'case' + (c.key === chosen ? ' on' : ''), 'aria-pressed': String(c.key === chosen), onclick: () => open(c.key, true) },
      h('span', { class: 'row between' }, h('b', {}, money(c.amount)), c.verdict ? chip(...DECIDED[c.verdict]) : null),
      h('span', {}, c.rules.map((r) => check.rules[r]).join(', ')),
      h('span', { class: 'muted small' }, `${moment(c.start, timed)} \u00b7 ${c.card}`))),
    cases.length > SHOWN ? h('p', { class: 'muted small' }, `The ${SHOWN} largest of ${num(cases.length)} are listed. Raise a limit to get fewer.`) : null,
    cases.length ? null : h('div', { class: 'empty' }, check.cases.length ? (filter === 'open' ? 'Every alert has been reviewed.' : 'None.') : 'No payment broke a limit.'));
  }

  async function open(key, moved) {
    chosen = key;
    drawList();
    detail.inert = loaded !== key;      // the buttons still belong to the previous alert
    const d = await get('/api/checks/case', { id: check.id, key });
    if (chosen !== key) return;
    loaded = key;
    detail.inert = false;
    if (d.error) return clear(detail, callout('error', d.error, 'err'));
    const c = d.case, note = h('input', { type: 'text', id: 'case-note', value: c.note, maxlength: 500, placeholder: 'For example: called the customer' });
    const decide = (verdict, label, cls, i) => h('button', { class: 'btn ' + (c.verdict === verdict ? '' : cls), 'aria-pressed': String(c.verdict === verdict), onclick: () => save(c, verdict, note.value) }, icon(i), label);
    clear(detail, h('div', { class: 'grid' },
      h('div', {}, h('h3', {}, `${money(c.amount)} on ${c.card}`), h('p', { class: 'muted' }, `${num(c.flagged)} flagged ${c.flagged === 1 ? 'payment' : 'payments'}, ${moment(c.start, timed)}${c.end !== c.start ? ' to ' + moment(c.end, timed) : ''}. This card has ${num(d.card_payments)} in the file.`)),
      h('div', {}, c.reasons.map((r) => h('p', { class: 'reason' }, icon('flag'), h('span', {}, h('b', {}, check.rules[r.rule] + '. '), r.text)))),
      h('div', { class: 'field' }, h('label', { for: 'case-note' }, 'Note (optional)'), note),
      h('div', { class: 'row' }, decide('fraud', 'Fraud', 'tonal', 'gpp_bad'), decide('ok', 'False alarm', 'tonal', 'check_circle'),
        c.verdict ? h('button', { class: 'btn text', onclick: () => save(c, null, '') }, 'Undo') : null),
      h('div', {}, h('h4', { style: { marginBottom: '6px' } }, 'This card around that time'),
        table([{ key: 'flagged', label: '', fmt: (v) => (v ? h('span', { title: 'Flagged' }, icon('flag'), h('span', { class: 'sr' }, 'Flagged')) : '') }, { key: 'at', label: 'When', fmt: (v) => (timed ? v.replace('T', ' ') : v.slice(0, 10)) }, { key: 'amount', label: 'Amount', num: true, fmt: money },
          ...[['merchant', 'Shop'], ['category', 'Category'], ['reference', 'Reference']].filter(([k]) => d.rows.some((r) => r[k])).map(([key, label]) => ({ key, label, fmt: (v) => v || '-' })), { key: 'line', label: 'Line', num: true, fmt: place }],
        d.rows, { height: '360px', rowClass: (r) => (r.flagged ? 'flag' : '') }),
        d.left_out ? h('p', { class: 'muted small' }, `${num(d.left_out)} more payments are not shown.`) : null)));
    if (moved && matchMedia('(max-width: 900px)').matches) detail.scrollIntoView({ block: 'start' });
  }

  async function save(c, verdict, note) {
    if (saving) return;
    saving = true;
    try { await store(c, verdict, note); } finally { saving = false; }
  }

  async function store(c, verdict, note) {
    const r = await post('/api/checks/decide', { id: check.id, key: c.key, verdict, note });
    if (r.error) return snackbar(r.error);
    const at = shown().findIndex((x) => x.key === c.key);
    Object.assign(check, await get('/api/checks/open', { id: check.id }));
    changed();
    snackbar(verdict ? `Saved as ${DECIDED[verdict][0].toLowerCase()}` : 'Decision removed');
    const left = shown();
    chosen = filter === 'open' ? left[Math.min(Math.max(at, 0), left.length - 1)]?.key ?? null : c.key;
    draw();
    list.querySelector('.case.on')?.focus({ preventScroll: true });
  }

  // Shortcuts work only while the focus is inside the review, so they never surprise anyone typing elsewhere.
  function onKey(e) {
    if (e.target.matches('input, select') || e.ctrlKey || e.metaKey || e.altKey) return;
    const cases = shown().slice(0, SHOWN), at = cases.findIndex((c) => c.key === chosen), key = e.key.toLowerCase();
    if (at < 0) return;
    if (key === 'arrowdown' || key === 'arrowup') {
      open(cases[Math.min(Math.max(at + (key === 'arrowdown' ? 1 : -1), 0), cases.length - 1)].key, false);
      list.querySelector('.case.on')?.focus();
    } else if (key === 'f' || key === 'a') save(cases[at], key === 'f' ? 'fraud' : 'ok', loaded === chosen ? detail.querySelector('#case-note').value : cases[at].note);
    else if (key === 'n') detail.querySelector('#case-note')?.focus();
    else return;
    e.preventDefault();
  }

  function draw() {
    chosen = chosen ?? shown()[0]?.key ?? null;
    drawList();
    if (chosen !== null) open(chosen, false);
    else { loaded = null; detail.inert = false; clear(detail, h('div', { class: 'empty' }, check.cases.length ? 'Nothing is left in this list. Make the report above, or see what your decisions say under Limits.' : 'Nothing looked unusual with the current limits. You can lower them under Limits.')); }
  }

  draw();
  return h('div', { class: 'grid', onkeydown: onKey }, h('div', { class: 'row between' }, bar, h('span', { class: 'muted small keys' }, 'Keys: \u2191 \u2193 to move, F fraud, A false alarm, N note')), h('div', { class: 'case-layout' }, list, detail));
}
