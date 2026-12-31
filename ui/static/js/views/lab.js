// lab.js : Fraud Lab - design a payment pattern, send it through the live pipeline, see which rule caught it.
import { h, icon, clear, num, zar, time, card, pageHead, table, callout, chip } from '../ui.js';
import { get, post } from '../api.js';
import { pref, setPref } from '../prefs.js';

let refs = {}, info = null, form = null, chosen = null, busy = false;

const seconds = (s) => (s % 60 === 0 ? s / 60 + ' min' : s + ' s');

function field(key, label, input) {
  input.id = 'lab-' + key;
  return h('div', { class: 'field' }, h('label', { for: input.id }, label), input);
}

function number(key, label) {
  const [min, max] = info.limits[key];
  return field(key, label, h('input', { type: 'number', min, max, step: key === 'amount' ? 'any' : 1, value: form[key],
    oninput: (e) => { form[key] = +e.target.value; chosen = null; drawPresets(); } }));
}

function drawPresets() {
  clear(refs.presets, info.scenarios.map((s) => h('button', { class: 'preset' + (chosen === s.key ? ' on' : ''), 'aria-pressed': String(chosen === s.key), disabled: busy,
    onclick: () => { chosen = s.key; form = { ...s.form }; drawPresets(); drawForm(); run(); } }, h('b', {}, s.title), h('span', {}, s.text))));
}

function drawForm() {
  clear(refs.form, h('form', { onsubmit: (e) => { e.preventDefault(); run(); } },
    h('div', { class: 'lab-fields' },
      number('amount', 'Amount per payment (R)'), number('count', 'Number of payments'), number('gap_s', 'Seconds between them'),
      field('category', 'Merchant category', h('select', { onchange: (e) => { form.category = e.target.value; chosen = null; drawPresets(); } },
        info.categories.map((c) => h('option', { value: c, selected: c === form.category }, c)))),
      h('button', { class: 'btn', type: 'submit', disabled: busy }, icon('send'), 'Send payments'))));
}

function velocityText(v) {
  return `At most ${v.seen} of these payments fell inside one ${seconds(v.window_s)} window. The rule fires above ${v.threshold}.`;
}

function amountText(a) {
  if (a.baseline === null) return 'Not checked: no valid payment to compare with a category average.';
  return `${zar(a.amount)} against a limit of ${zar(a.limit)}: ${a.multiplier} times the ${zar(a.baseline)} average of the ${num(a.baseline_count)} payments in this category over 10 minutes.`;
}

function verdict(r) {
  if (r.dead_lettered) return callout('report', [h('b', {}, 'Stopped before the fraud rules. '), `${num(r.dead_lettered)} payment went to the dead-letter container because a required field was missing. It is kept for audit and never reaches the statistics.`], 'warn');
  if (r.caught) return callout('crisis_alert', [h('b', {}, `Caught at payment ${r.caught_at} of ${r.payments.length}. `), `Card ${r.card_id} is now on the analyst queue under Analytics, Fraud trends.`], 'err');
  return callout('check_circle', [h('b', {}, 'No alert. '), r.payments.length > r.velocity.threshold
    ? `You got past both velocity rules by staying at or below ${r.velocity.threshold} payments in ${seconds(r.velocity.window_s)} and ${r.slow_velocity.threshold} in ${seconds(r.slow_velocity.window_s)}. A stricter limit would catch this, at the cost of more false alerts: try it in Transform, Job settings, then compare the scores in Analytics, Detection quality.`
    : 'To the pipeline this looks like normal spending.']);
}

function rule(title, fired, text) {
  return h('div', { class: 'rule' }, h('div', { class: 'row between' }, h('h4', {}, title), chip(fired ? 'Fired' : 'Did not fire', fired ? 'bad' : '', fired ? 'crisis_alert' : 'remove')), h('p', { class: 'muted' }, text));
}

function outcome(p) {
  if (p.dead_letter) return chip(p.dead_letter, 'warn', 'report');
  const hits = [p.velocity ? 'velocity' : null, p.slow_velocity ? 'slow velocity' : null, p.high_amount ? 'high amount' : null].filter(Boolean);
  return hits.length ? chip('Alert: ' + hits.join(' and '), 'bad', 'crisis_alert') : 'stored, no alert';
}

function drawResult(r) {
  if (r.error) return clear(refs.result, callout('error', r.error, 'err'));
  clear(refs.result, card('What the pipeline did', `Card ${r.card_id}, ${r.customer.customer_name || 'unknown'} (fictional), mixed into ${seconds(r.seconds)} of other traffic`, h('div', { class: 'grid' },
    verdict(r),
    h('div', { class: 'grid g3' }, rule('Velocity rule', r.velocity.fired, velocityText(r.velocity)), rule('Slow velocity rule', r.slow_velocity.fired, velocityText(r.slow_velocity)), rule('High-amount rule', r.high_amount.fired, amountText(r.high_amount))),
    table([{ key: 'n', label: 'Payment', num: true }, { key: 'event_time', label: 'Event time', fmt: time }, { key: 'category', label: 'Category' },
      { key: 'amount', label: 'Amount', num: true, fmt: zar }, { key: 'velocity', label: 'Outcome', fmt: (v, row) => outcome(row) }], r.payments, { height: '360px' }))));
}

async function run() {
  if (busy) return;
  busy = true;
  drawPresets(); drawForm();
  clear(refs.result, h('div', { class: 'card empty', role: 'status' }, 'Sending your payments and waiting for the watermark to pass them...'));
  setPref('lab.form', form);
  let result;
  try { result = await post('/api/lab/run', form); } catch { result = { error: 'The pipeline did not answer. Reload the page and try again.' }; }
  busy = false;
  drawPresets(); drawForm(); drawResult(result);
  refs.ctx.refreshStatus();
}

export default {
  async mount(root, ctx) {
    info = await get('/api/lab/scenarios');
    form = { ...info.scenarios[1].form, ...pref('lab.form', {}) };
    chosen = null;
    refs = { ctx, presets: h('div', { class: 'presets' }), form: h('div'), result: h('div', { 'aria-live': 'polite' }) };
    root.append(pageHead('Fraud Lab', 'Can you get a stolen card past this pipeline?',
      'Pick an attack or design your own. Your payments join the live stream of simulated card traffic, pass through the same windows and rules, and you see what fired and why.',
      [h('a', { class: 'btn tonal', href: '#/checks' }, icon('fact_check'), 'Check your own payments')]),
      refs.presets, card('Design your own', null, refs.form), refs.result);
    drawPresets(); drawForm();
    clear(refs.result, h('div', { class: 'card empty' }, 'Choose an attack above to send it through the pipeline.'));
  },
};
