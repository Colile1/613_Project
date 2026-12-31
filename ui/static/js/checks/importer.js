// importer.js : load a file of payments - pick it, confirm what the columns hold, start the check.
import { h, icon, clear, append, num, card, table, callout } from '../ui.js';
import { post, hosted } from '../api.js';

const MAX_BYTES = 20e6;
const PRIVATE = hosted ? 'The file is read inside this browser tab and is not uploaded. Full card numbers are cut to their last four digits before anything is saved.'
  : 'The file is read by the app on this computer and is not sent anywhere. Full card numbers are cut to their last four digits before anything is saved.';

// Text of a file in the encodings spreadsheets and banks use.
async function textOf(file) {
  const bytes = new Uint8Array(await file.arrayBuffer());
  if (bytes[0] === 0xff && bytes[1] === 0xfe) return new TextDecoder('utf-16le').decode(bytes);
  try { return new TextDecoder('utf-8', { fatal: true }).decode(bytes); } catch { return new TextDecoder('windows-1252').decode(bytes); }
}

export function importer(onDone) {
  const body = h('div', { 'aria-live': 'polite' });
  const fail = (text) => { start(); append(body, h('div', { style: { marginTop: '12px' } }, callout('error', text, 'err'))); };
  const busy = (text) => clear(body, h('div', { class: 'empty', role: 'status' }, text));

  async function send(path, payload, message) {
    busy(message);
    let r;
    try { r = await post(path, payload); } catch { r = { error: 'The app did not answer. Reload the page and try again.' }; }
    if (r.error) fail(r.error);
    return r.error ? null : r;
  }

  async function read(file) {
    if (!file) return;
    if (file.size > MAX_BYTES) return fail('The file is larger than 20 MB. Split it by month and check each part.');
    const text = await textOf(file);
    const found = await send('/api/checks/preview', { text }, 'Reading ' + file.name + '...');
    if (found) columns(file, text, found);
  }

  function start() {
    const input = h('input', { type: 'file', accept: '.csv,.txt,.tsv,text/csv', id: 'check-file', class: 'file-input', onchange: () => read(input.files[0]) });
    const zone = h('div', { class: 'drop',
      ondragover: (e) => { e.preventDefault(); zone.classList.add('over'); }, ondragleave: () => zone.classList.remove('over'),
      ondrop: (e) => { e.preventDefault(); zone.classList.remove('over'); read(e.dataTransfer.files[0]); } },
      h('p', {}, h('b', {}, 'Drop a CSV file of payments here'), ', or choose one.'),
      h('div', { class: 'row', style: { justifyContent: 'center' } }, input, h('label', { class: 'btn', for: 'check-file' }, icon('upload_file'), 'Choose a file'),
        h('button', { class: 'btn tonal', onclick: trySample }, icon('storefront'), 'Try a sample shop')),
      h('p', { class: 'muted small' }, 'It needs a date and an amount. A card column and a time of day let every rule run. Most banks, card machines and shops can export this.'));
    clear(body, zone, h('p', { class: 'muted small privacy' }, icon('lock'), PRIVATE));
  }

  async function trySample() {
    const r = await send('/api/checks/sample', {}, 'Checking a month of sample payments...');
    if (r) onDone(r.id);
  }

  // Shows the guess for every column next to the first rows, so a wrong guess is easy to see.
  function columns(file, text, found) {
    const mapping = { ...found.guess };
    let order = '';
    const name = h('input', { type: 'text', id: 'check-name', value: file.name.replace(/\.[^.]+$/, ''), maxlength: 120 });
    const choose = (f) => h('div', { class: 'field' }, h('label', { for: 'map-' + f.key }, f.label + (f.required ? '' : ' (optional)')),
      h('select', { id: 'map-' + f.key, onchange: (e) => { mapping[f.key] = e.target.value === '' ? null : +e.target.value; } },
        h('option', { value: '' }, f.key === 'card' ? 'Not in the file: treat it as one card' : f.required ? 'Choose a column' : 'Not in the file'),
        found.columns.map((c, i) => h('option', { value: i, selected: mapping[f.key] === i }, c))));
    const go = async () => {
      const r = await send('/api/checks/import', { name: name.value, text, mapping, days_first: order === '' ? null : order === 'day' }, `Checking ${num(found.lines)} lines...`);
      if (r) onDone(r.id);
    };
    clear(body, h('form', { class: 'grid', onsubmit: (e) => { e.preventDefault(); go(); } },
      h('p', {}, `${num(found.lines)} lines found in ${file.name}. Check that each column was recognised.`),
      h('div', { class: 'map-fields' }, h('div', { class: 'field' }, h('label', { for: 'check-name' }, 'Name of this check'), name), found.fields.map(choose),
        h('div', { class: 'field' }, h('label', { for: 'check-order' }, 'Dates like 03/04/2026 mean'),
          h('select', { id: 'check-order', onchange: (e) => { order = e.target.value; } },
            [['', 'Work it out from the file'], ['day', '3 April (day first)'], ['month', '4 March (month first)']].map(([v, l]) => h('option', { value: v }, l))))),
      h('div', {}, h('h4', { style: { marginBottom: '6px' } }, 'The first lines'), table(found.columns.map((c, i) => ({ key: i, label: c })), found.rows)),
      h('div', { class: 'row' }, h('button', { class: 'btn', type: 'submit' }, icon('fact_check'), 'Check these payments'), h('button', { class: 'btn text', type: 'button', onclick: start }, 'Choose another file'))));
  }

  start();
  return card('Check a file', null, body);
}
