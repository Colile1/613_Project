// quality.js : Analytics > Detection quality - the rules scored against the fraud the simulator injected.
import { h, num, zar, stat, card, table, callout } from '../ui.js';
import { get } from '../api.js';
import { lineChart } from '../charts.js';

const share = (v) => (v === null ? '-' : (v * 100).toFixed(v > 0 && v < 1 ? 1 : 0) + '%');

export async function renderQuality() {
  const d = await get('/api/evaluation');
  const [fast, slow, amount] = d.rules;
  if (!d.attacks.fraud && !amount.fraud) return callout('info', 'No labelled fraud in this session yet. Generate a few minutes of traffic first.');
  return h('div', { class: 'grid' },
    h('div', { class: 'grid g4' },
      stat('Card-testing attacks caught', `${num(d.attacks.caught)} of ${num(d.attacks.fraud)}`, 'by either velocity rule', 'speed'),
      stat('Amount spikes caught', `${num(amount.caught)} of ${num(amount.fraud)}`, d.without_baseline ? num(d.without_baseline) + ' came before there was an average to compare with' : 'high-amount rule', 'crisis_alert'),
      stat('Spike value caught', zar(d.zar_caught), 'of ' + zar(d.zar_at_risk) + ' injected', 'payments'),
      stat('False alerts', num(fast.false_alerts + slow.false_alerts + amount.false_alerts), 'in ' + num(d.payments) + ' payments', 'notifications_off')),
    h('div', { class: 'grid g2' },
      card('Choosing the amount multiplier', 'A payment alerts when it exceeds this many times its category average. Set to ' + d.multiplier + 'x now',
        lineChart({ series: [
          { name: 'Recall: spikes caught', color: '--s1', points: d.curve.map((r) => ({ t: r.multiplier, v: (r.recall ?? 0) * 100 })) },
          { name: 'Precision: alerts that are fraud', color: '--s2', points: d.curve.map((r) => ({ t: r.multiplier, v: (r.precision ?? 0) * 100 })) }],
        fmtY: (v) => v.toFixed(0) + '%', height: 260 })),
      card('Scorecard', null, table([{ key: 'target', label: 'Rule for' }, { key: 'caught', label: 'Caught', num: true, fmt: (v, r) => (r.fraud ? `${num(v)} of ${num(r.fraud)} (${share(r.recall)})` : 'none yet') }, { key: 'alerts', label: 'Alerts', num: true, fmt: num }, { key: 'false_alerts', label: 'False', num: true, fmt: num },
        { key: 'precision', label: 'Precision', num: true, fmt: share }], d.rules))),
    callout('science', 'The simulator labels the fraud it injects; the rules never see the labels. These scores show how the rules behave on simulated fraud, not on real card data. Slow attacks count once their last payment is in. Payments you send from the Fraud Lab are left out.'));
}
