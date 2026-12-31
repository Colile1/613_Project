// limits.js : the limits of one check, and what the decisions say about them.
import { h, icon, clear, num, card, table, callout, snackbar } from '../ui.js';
import { get, post } from '../api.js';

const RULES = [
  ['fast', 'Many payments in 5 minutes', [['fast_limit', 'More than this many on one card', 1]]],
  ['slow', 'Many payments in 10 minutes', [['slow_limit', 'More than this many on one card', 1]]],
  ['amount', 'Unusually large amount', [['amount_limit', 'More than this many times the usual amount', 'any'], ['amount_floor', 'And at least this amount', 'any']]],
  ['repeat', 'Same payment twice within 10 minutes', []],
  ['hours', 'Outside opening hours', [['open_from', 'Open from (hour, 0 to 24)', 1], ['open_to', 'Until (hour, 0 to 24)', 1]]],
];
const NAMES = { fast_limit: 'Many payments in 5 minutes', slow_limit: 'Many payments in 10 minutes', amount_limit: 'Unusually large amount' };
const count = (n, word) => `${num(n)} ${word}${n === 1 ? '' : 's'}`;

function advice(t, apply) {
  if (!t.decided) return callout('rule', 'Mark alerts as fraud or false alarm first. This page then shows which limits would have kept the fraud and dropped the false alarms.');
  if (t.decided < t.needed) return callout('rule', `You have decided on ${count(t.decided, 'alert')}. After ${t.needed}, this page can suggest a limit.`);
  const s = t.suggestion;
  if (!s) return callout('check_circle', t.ok ? 'No single change removes false alarms without losing fraud you confirmed or adding alerts to review. Keep the current limits.' : 'You have marked no false alarms, so there is nothing to improve yet.');
  return callout('lightbulb', [h('p', {}, h('b', {}, `Raise the limit for "${NAMES[s.setting]}" from ${s.now} to ${s.value}. `),
    `That removes ${count(s.false_removed - t.now.false_removed, 'false alarm')} and still catches ${t.now.fraud_caught ? 'all ' + num(s.fraud_caught) + ' of the frauds caught now' : 'everything you confirmed'}.`),
    h('button', { class: 'btn sm', onclick: () => apply({ [s.setting]: s.value }) }, 'Use this limit')]);
}

export function limits(check, reload) {
  const values = { ...check.settings }, evidence = h('div', { class: 'empty', role: 'status' }, 'Comparing limits...');
  const apply = async (change) => {
    const r = await post('/api/checks/settings', { id: check.id, ...change });
    if (r.error) return snackbar(r.error);
    snackbar('Checked again with the new limits');
    reload();
  };
  const off = (rule) => !check.summary.has_time && rule !== 'amount';
  const form = h('form', { class: 'grid', onsubmit: (e) => { e.preventDefault(); apply(values); } },
    h('div', { class: 'grid g5' }, RULES.map(([rule, title, fields]) => h('div', { class: 'rule' },
      h('label', { class: 'switch' }, h('input', { type: 'checkbox', checked: values[rule + '_on'] && !off(rule), disabled: off(rule), onchange: (e) => { values[rule + '_on'] = e.target.checked; } }), h('b', {}, title)),
      off(rule) ? h('p', { class: 'muted small' }, 'Needs a time of day in the file.') : null,
      fields.map(([key, label, step]) => h('div', { class: 'field', style: { marginTop: '10px' } }, h('label', { for: key }, label),
        h('input', { type: 'number', id: key, value: values[key], step, min: ['amount_floor', 'open_from', 'open_to'].includes(key) ? 0 : 1, max: key.startsWith('open_') ? 24 : null, disabled: off(rule), oninput: (e) => { values[key] = e.target.value; } })))))),
    h('div', { class: 'row' }, h('button', { class: 'btn', type: 'submit' }, icon('replay'), 'Check again')));

  get('/api/checks/tuning', { id: check.id }).then((t) => {
    if (t.error) return clear(evidence, callout('error', t.error, 'err'));
    evidence.className = 'grid';
    evidence.removeAttribute('role');
    clear(evidence, advice(t, apply), t.decided ? [
      table([{ key: 'value', label: 'Flag more than', fmt: (v, r) => (r.current ? h('b', {}, `${v} ${r.label} (now)`) : `${v} ${r.label}`) },
        { key: 'fraud_caught', label: 'Fraud still caught', num: true, fmt: (v) => `${num(v)} of ${num(t.fraud)}` }, { key: 'false_alarms', label: 'False alarms left', num: true, fmt: (v) => `${num(v)} of ${num(t.ok)}` },
        { key: 'undecided', label: 'Alerts not reviewed', num: true, fmt: num }], t.rows, { height: '420px' }),
      h('p', { class: 'muted small' }, 'Each row changes one limit and keeps the others. These numbers come only from alerts you decided on. Fraud that no rule flagged is not in them, so a limit that looks perfect here can still miss fraud.')] : null);
  });
  return h('div', { class: 'grid' }, card('Limits', 'Change what counts as unusual, then check the same file again. Your decisions are kept.', form), card('What your decisions say', null, evidence));
}
