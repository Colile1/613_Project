// carry.js : "Save my work" and "Open my work" - take every check to another device in one locked file.
import { h, icon, num, card, dialog, callout, clear, snackbar } from '../ui.js';
import { get, post, hosted } from '../api.js';
import { lock, unlock, isLocked } from './vault.js';

const MIN_LENGTH = 10, MAX_BYTES = 200e6;
const plural = (n) => `${num(n)} ${n === 1 ? 'check' : 'checks'}`;

// A dialog that asks for a password. `work` gets it and returns an error text, or null when it is done.
function askPassword(title, intro, action, isNew, work) {
  const problem = h('div', { role: 'alert' });
  const field = (id, label) => h('div', { class: 'field' }, h('label', { for: id }, label),
    h('input', { type: 'password', id, required: true, autocomplete: isNew ? 'new-password' : 'off', 'aria-describedby': isNew ? 'work-hint' : null }));
  const first = field('work-password', 'Password'), again = isNew ? field('work-again', 'The same password again') : null;
  const inputs = [first, again].filter(Boolean).map((f) => f.querySelector('input'));
  const go = h('button', { class: 'btn', type: 'submit' }, icon(isNew ? 'download' : 'folder_open'), action);
  const fail = (text) => { clear(problem, callout('error', text, 'err')); inputs[0].focus(); };
  const form = h('form', { class: 'grid', onsubmit: async (e) => {
    e.preventDefault();
    const password = inputs[0].value;
    clear(problem);
    if (isNew && password.length < MIN_LENGTH) return fail(`Use at least ${MIN_LENGTH} characters. Four unrelated words work well.`);
    if (isNew && password !== inputs[1].value) return fail('The two passwords are not the same.');
    go.disabled = true;
    let error;
    try { error = await work(password); } catch (err) { error = err.message || 'Something went wrong. Try again.'; }
    go.disabled = false;
    return error ? fail(error) : box.remove();
  } }, intro, first, again, isNew ? h('p', { class: 'muted small', id: 'work-hint' }, `At least ${MIN_LENGTH} characters. Write it down somewhere safe: nobody can recover it, and the file cannot be opened without it.`) : null,
    h('label', { class: 'row small' }, h('input', { type: 'checkbox', onchange: (e) => inputs.forEach((i) => { i.type = e.target.checked ? 'text' : 'password'; }) }), 'Show the password'),
    problem, h('div', { class: 'row' }, go));
  const box = dialog(title, form);
  inputs[0].focus();
}

function saveFile(blob, name) {
  const a = h('a', { href: URL.createObjectURL(blob), download: name });
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

function save(count) {
  askPassword('Save my work', h('p', {}, `This saves ${plural(count)} with every payment, limit, decision and note in one locked file. To continue on another device, open the file there.`), 'Save the file', true, async (password) => {
    const found = await get('/api/work');
    if (found.error) return found.error;
    saveFile(await lock(found.text, password), `fraud-checks-${new Date().toISOString().slice(0, 10)}.locked`);
    snackbar(`${plural(found.checks)} saved`);
    return null;
  });
}

async function open(file, done) {
  if (file.size > MAX_BYTES) return snackbar('This file is too large to be saved work.');
  let bytes;
  try { bytes = new Uint8Array(await file.arrayBuffer()); } catch { return snackbar('The file could not be opened.'); }
  if (!isLocked(bytes)) return snackbar('This is not a file made with "Save my work".');
  return askPassword('Open my work', h('p', {}, `Enter the password of ${file.name}. Checks that are already here are kept; for each alert the newest decision counts.`), 'Open the file', false, async (password) => {
    const text = await unlock(bytes, password);
    if (text === null) return 'The password is wrong, or the file is damaged.';
    const r = await post('/api/work', { text });
    if (r.error) return r.error;
    if (hosted) (await import('../hosted/offline.js')).keepData();
    done();
    snackbar([[r.added, 'added'], [r.updated, 'updated'], [r.same, 'already up to date']].filter(([n]) => n).map(([n, what]) => `${plural(n)} ${what}`).join(', ') || 'The file holds no checks');
    return null;
  });
}

// The card on the Check payments page. `count` is the number of checks here; `done` redraws the page.
export function carry(count, done) {
  const input = h('input', { type: 'file', id: 'work-file', class: 'file-input', onchange: async () => { const [file] = input.files; input.value = ''; if (file) await open(file, done); } });
  return card('Use another device, or keep a backup', null, h('div', { class: 'grid' },
    h('p', {}, hosted ? 'Your checks are kept in this browser only. There is no account: save them as one file, locked with your password, and open it on any device.'
      : 'Save your checks as one file, locked with your password, and open it on any device, or in the online demo.'),
    h('div', { class: 'row' }, h('button', { class: 'btn tonal', disabled: !count, onclick: () => save(count) }, icon('lock'), 'Save my work'),
      input, h('label', { class: 'btn tonal', for: 'work-file' }, icon('folder_open'), 'Open my work'))));
}
