// api.js : tiny JSON client for the control-centre API.
// Local edition: HTTP to the Python server. In-browser edition (built by
// site/build.py): messages to the same Python code running in a Web Worker.

export const hosted = document.querySelector('meta[name="edition"]')?.content === 'browser';
const engine = hosted ? await import('./hosted/client.js') : null;

const textParams = (params) => Object.fromEntries(Object.entries(params)
  .filter(([, v]) => v !== undefined && v !== null && v !== '').map(([k, v]) => [k, String(v)]));

export async function get(path, params = {}) {
  if (engine) return engine.call('GET', path, textParams(params));
  const q = new URLSearchParams(textParams(params));
  const res = await fetch(path + (q.toString() ? '?' + q : ''));
  return res.json();
}

export async function post(path, body = {}) {
  if (engine) return engine.call('POST', path, body);
  const res = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  return res.json();
}

// Downloads a file the API generates (CSV / JSON exports). Returns an error message or null.
export async function getFile(path, params) {
  let file;
  if (engine) {
    const r = await engine.call('GET', path, textParams(params));
    if (r.error) return r.error;
    file = { name: r.__file__.name, blob: new Blob([r.__file__.body], { type: r.__file__.type }) };
  } else {
    const res = await fetch(path + '?' + new URLSearchParams(textParams(params)));
    const name = (res.headers.get('Content-Disposition') || '').match(/filename="([^"]+)"/);
    if (!name) return (await res.json()).error || 'The export failed.';
    file = { name: name[1], blob: await res.blob() };
  }
  const a = document.createElement('a');
  a.href = URL.createObjectURL(file.blob);
  a.download = file.name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  return null;
}
