// worker.js : runs the Python pipeline off the main thread (in-browser edition).
// Messages in:  {type:'boot', engineUrl} | {type:'call', id, method, path, payload} | {type:'visible', visible}
// Messages out: {type:'progress', step} | {type:'ready', firstVisit} | {type:'reply', id, json} | {type:'failed', message}
const PYODIDE = new URL('../../runtime/', import.meta.url).href;      // served with the site, see site/runtime.py
const STORE = '/store', DB_FILE = STORE + '/control_centre.db';
const TICK_MS = 500, SAVE_MS = 10000;

let py = null, engine = null, visible = true, changed = false, saving = false;
const step = (name) => postMessage({ type: 'progress', step: name });

// Copies between the in-memory file system and IndexedDB (load = true reads from IndexedDB).
const sync = (load) => new Promise((resolve) => py.FS.syncfs(load, (err) => resolve(!err)));

async function save() {
  if (!changed || saving) return;
  saving = true;
  changed = false;
  await sync(false);
  saving = false;
}

// Opens the saved database; if it cannot be read, starts again with a new one.
function openEngine() {
  engine = py.pyimport('ui.browser.engine');
  try { return engine.boot(DB_FILE); } catch (err) {
    console.warn('Saved demo data could not be opened, starting fresh.', err);
    for (const name of py.FS.readdir(STORE)) if (!name.startsWith('.')) py.FS.unlink(STORE + '/' + name);
    return engine.boot(DB_FILE);
  }
}

async function boot(engineUrl) {
  step('runtime');
  const { loadPyodide } = await import(PYODIDE + 'pyodide.mjs');
  py = await loadPyodide({ indexURL: PYODIDE });
  step('engine');
  const res = await fetch(engineUrl);
  if (!res.ok) throw new Error('engine.zip: HTTP ' + res.status);
  py.unpackArchive(await res.arrayBuffer(), 'zip', { extractDir: '/app' });
  py.runPython('import sys; sys.path.insert(0, "/app")');
  py.FS.mkdirTree(STORE);
  py.FS.mount(py.FS.filesystems.IDBFS, {}, STORE);
  await sync(true);
  step('data');
  const firstVisit = openEngine();
  changed = true;
  setTimeout(tick, TICK_MS);
  setInterval(save, SAVE_MS);
  postMessage({ type: 'ready', firstVisit });
}

// Advances the simulated clock. The next tick is scheduled only when this one is done.
function tick() {
  if (visible && engine.tick()) changed = true;
  setTimeout(tick, TICK_MS);
}

onmessage = async ({ data }) => {
  if (data.type === 'boot') {
    try { await boot(data.engineUrl); } catch (err) { postMessage({ type: 'failed', message: String(err?.message || err) }); }
  } else if (data.type === 'visible') {
    visible = data.visible;
    if (!visible && py) save();
  } else if (data.type === 'call') {
    const json = engine.handle(data.method, data.path, data.payload);
    if (data.method === 'POST') changed = true;
    postMessage({ type: 'reply', id: data.id, json });
  }
};
