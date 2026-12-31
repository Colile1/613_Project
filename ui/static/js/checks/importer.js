// importer.js : load a file of payments - pick it, confirm what the columns hold, start the check.
import { h, icon, clear, append, num, card, table, callout } from '../ui.js';
import { post, hosted } from '../api.js';
import { pref, setPref } from '../prefs.js';

const MAX_BYTES = 20e6;
const PRIVATE = hosted ? 'The file is read inside this browser tab and is not uploaded. Full card numbers are cut to their last four digits before anything is saved.'
  : 'The file is read by the app on this computer and is not sent anywhere. Full card numbers are cut to their last four digits before anything is saved.';

// One file as the engine wants it: an Excel workbook as base64, anything else as text.
async function pack(file) {
  const bytes = new Uint8Array(await file.arrayBuffer());
  const isBook = (bytes[0] === 0x50 && bytes[1] === 0x4b) || (bytes[0] === 0xd0 && bytes[1] === 0xcf);
  return isBook ? { name: file.name, workbook: await base64(file) } : { name: file.name, text: textOf(bytes) };
}

const base64 = (file) => new Promise((resolve, reject) => {
  const reader = new FileReader();
  reader.onload = () => resolve(reader.result.slice(reader.result.indexOf(',') + 1));
  reader.onerror = () => reject(reader.error);
  reader.readAsDataURL(file);
});

// Text in the encodings spreadsheets and banks use.
function textOf(bytes) {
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

  async function read(picked) {
    const chosen = [...picked].sort((a, b) => a.name.localeCompare(b.name, 'en', { numeric: true }));
    if (!chosen.length) return;
    if (chosen.reduce((sum, f) => sum + f.size, 0) > MAX_BYTES) return fail('Together the files are larger than 20 MB. Split them by month and check each part.');
    const title = chosen.length === 1 ? chosen[0].name : chosen.length + ' files';
    busy('Reading ' + title + '...');
    let files;
    try { files = await Promise.all(chosen.map(pack)); } catch { return fail('The file could not be opened. Close it in other programs and try again.'); }
    const found = await send('/api/checks/preview', { files }, 'Reading ' + title + '...');
    if (found) columns(title, files, found);
  }

  function start() {
    const input = h('input', { type: 'file', accept: '.csv,.txt,.tsv,.xlsx,text/csv', multiple: true, id: 'check-file', class: 'file-input', onchange: () => read(input.files) });
    const zone = h('div', { class: 'drop',
      ondragover: (e) => { e.preventDefault(); zone.classList.add('over'); }, ondragleave: () => zone.classList.remove('over'),
      ondrop: (e) => { e.preventDefault(); zone.classList.remove('over'); read(e.dataTransfer.files); } },
      h('p', {}, h('b', {}, 'Drop an Excel or CSV file of payments here'), ', or choose one.'),
      h('div', { class: 'row', style: { justifyContent: 'center' } }, input, h('label', { class: 'btn', for: 'check-file' }, icon('upload_file'), 'Choose a file'),
        h('button', { class: 'btn tonal', onclick: trySample }, icon('storefront'), 'Try a sample shop')),
      h('p', { class: 'muted small' }, 'It needs a date and an amount. A card column and a time of day let every rule run. Most banks, card machines and shops can export this. Choose several months together to give the amount rule more history.'));
    clear(body, zone, h('p', { class: 'muted small privacy' }, icon('lock'), PRIVATE));
  }

  async function trySample() {
    const r = await send('/api/checks/sample', {}, 'Checking a month of sample payments...');
    if (r) onDone(r.id);
  }

  // Shows the guess for every column next to the first rows, so a wrong guess is easy to see.
  function columns(title, files, found) {
    const known = pref('checks.columns', {}), layout = found.columns.join('|').slice(0, 500);
    const mapping = { ...(known[layout] || found.guess) };      // the columns chosen last time for the same layout
    let order = '';
    const name = h('input', { type: 'text', id: 'check-name', value: title.replace(/\.[^.]+$/, ''), maxlength: 120 });
    const choose = (f) => h('div', { class: 'field' }, h('label', { for: 'map-' + f.key }, f.label + (f.required ? '' : ' (optional)')),
      h('select', { id: 'map-' + f.key, onchange: (e) => { mapping[f.key] = e.target.value === '' ? null : +e.target.value; } },
        h('option', { value: '' }, f.key === 'card' ? 'Not in the file: treat it as one card' : f.required ? 'Choose a column' : 'Not in the file'),
        found.columns.map((c, i) => h('option', { value: i, selected: mapping[f.key] === i }, c))));
    const go = async () => {
      const r = await send('/api/checks/import', { name: name.value, files, mapping, days_first: order === '' ? null : order === 'day' }, `Checking ${num(found.lines)} lines...`);
      if (!r) return;
      if (hosted) (await import('../hosted/offline.js')).keepData();
      setPref('checks.columns', Object.fromEntries([...Object.entries(known).filter(([k]) => k !== layout), [layout, mapping]].slice(-10)));
      onDone(r.id);
    };
    clear(body, h('form', { class: 'grid', onsubmit: (e) => { e.preventDefault(); go(); } },
      h('p', {}, `${num(found.lines)} lines found in ${title}${found.sheet ? `, sheet "${found.sheet}"` : ''}. ${known[layout] ? 'These are the columns you chose last time.' : 'Check that each column was recognised.'}`),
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
