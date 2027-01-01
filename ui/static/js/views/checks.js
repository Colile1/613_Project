// checks.js : Check payments - load a file, review what the rules flag, tune the limits, hand over a report.
import { h, icon, clear, num, time, stat, card, pageHead, tabs, table, callout, confirmDialog, snackbar } from '../ui.js';
import { get, post, getFile } from '../api.js';
import { importer } from '../checks/importer.js';
import { review, money, place } from '../checks/review.js';
import { limits } from '../checks/limits.js';
import { carry } from '../checks/carry.js';

const day = (iso) => iso.slice(0, 10);

async function remove(c, then) {
  if (!await confirmDialog('Delete this check?', `This deletes "${c.name}" with its payments and your decisions. The file you loaded is not touched.`)) return;
  await post('/api/checks/delete', { id: c.id });
  snackbar('Check deleted');
  then();
}

async function drawStart(root, go) {
  const d = await get('/api/checks');
  clear(root, pageHead('Check payments', 'Find suspicious payments in your own file', 'Load a list of card payments. The rules flag what looks unusual, with the reason. You decide what is fraud, then print or send the result.'),
    importer((id) => go('checks', id)),
    d.checks.length ? card('Your checks', null, table([
      { key: 'name', label: 'Name', fmt: (v, c) => h('a', { href: '#/checks/' + c.id }, v) }, { key: 'payments', label: 'Payments', num: true, fmt: num }, { key: 'decided', label: 'Alerts decided', num: true, fmt: num },
      { key: 'created_at', label: 'Loaded', fmt: (v) => `${day(v)} ${time(v)}` },
      { key: 'id', label: '', fmt: (v, c) => h('button', { class: 'icon-btn', title: 'Delete', 'aria-label': 'Delete ' + c.name, onclick: () => remove(c, () => drawStart(root, go)) }, icon('delete')) }], d.checks)) : null,
    carry(d.checks.length, () => drawStart(root, go)),
    callout('info', 'This is a screening aid, not proof of fraud. On public test data the starting limits found 25 of 26 stolen cards, but most alerts were still honest payments, so each one needs a person to look at it. The study is under Project files.'));
}

// What the user should know about how the file was read, before trusting the alerts.
function notes(c) {
  const f = c.facts, s = c.summary, out = [];
  if (!s.has_time) out.push('The file has dates but no times, so only the amount rule could run.');
  if (f.date_order_unclear) out.push('Every date fits both day first and month first. ' + (f.days_first ? 'Day' : 'Month') + ' first was used. If that is wrong, load the file again and choose the order.');
  if (f.in_utc) out.push('Times in this file carry a time zone, so they are shown in UTC. South African time is 2 hours later. Set opening hours in UTC too.');
  if (f.spent_is_negative) out.push('Spending is negative in this file, so negative amounts were read as payments.');
  if (s.amount_checked < s.payments / 2) out.push(`The amount rule could judge only ${num(s.amount_checked)} of ${num(s.payments)} payments. The others had too few earlier payments to compare with.`);
  for (const x of f.skipped) out.push(`${x.reason}: ${num(x.count)} ${x.count === 1 ? 'line' : 'lines'} left out (${x.count > x.lines.length ? 'first ' : ''}${x.lines.map(place).join('; ')}).`);
  return out.length ? callout('info', h('ul', { class: 'plain' }, out.map((t) => h('li', {}, t)))) : null;
}

async function drawCheck(root, id, go) {
  const c = await get('/api/checks/open', { id });
  if (c.error) return clear(root, pageHead('Check payments', 'Check not found', c.error), h('div', {}, h('a', { class: 'btn', href: '#/checks' }, 'Back to your checks')));
  let tab = 'review';
  const top = h('div', { class: 'grid g4 totals' }), bar = h('div'), body = h('div');
  const totals = () => {
    const s = c.summary;
    clear(top, stat('Payments checked', num(s.payments), `${num(s.cards)} ${s.cards === 1 ? 'card' : 'cards'}, ${day(s.from)} to ${day(s.to)}`, 'receipt_long'),
      stat('Alerts to review', num(s.open), `of ${num(s.cases)} raised`, 'inbox'), stat('Confirmed fraud', num(s.fraud), `${money(s.fraud_amount)} in flagged payments`, 'gpp_bad'),
      stat('False alarms', num(s.ok), 'marked by you', 'check_circle'));
  };
  const draw = () => {
    totals();
    clear(bar, tabs([{ key: 'review', label: 'Review', icon: 'fact_check' }, { key: 'limits', label: 'Limits', icon: 'tune' }], tab, (key) => { tab = key; draw(); }));
    clear(body, tab === 'review' ? review(c, totals) : limits(c, async () => { Object.assign(c, await get('/api/checks/open', { id })); draw(); }));
  };
  const save = async (format) => { const problem = await getFile('/api/checks/export', { id, format }); if (problem) snackbar(problem); };
  clear(root, pageHead('Check payments', c.name, null, [
    h('a', { class: 'btn text', href: '#/checks' }, icon('arrow_back'), 'All checks'),
    h('button', { class: 'btn', onclick: () => save('html') }, icon('description'), 'Report'),
    h('button', { class: 'btn tonal', onclick: () => save('csv') }, icon('download'), 'Flagged payments (CSV)'),
    h('button', { class: 'icon-btn', title: 'Delete this check', 'aria-label': 'Delete this check', onclick: () => remove(c, () => go('checks')) }, icon('delete'))]),
    top, notes(c), bar, body);
  draw();
}

export default {
  mount: (root, ctx) => (ctx.sub ? drawCheck(root, ctx.sub, ctx.go) : drawStart(root, ctx.go)),
};
