// client.js : page side of the in-browser edition - start-up screen and message channel.
import { keepOffline } from './offline.js';

const STEPS = [['runtime', 'Downloading Python for the browser (about 6 MB)'], ['engine', 'Loading the fraud pipeline'], ['data', 'Streaming 8 minutes of card payments']];
const REPO = 'https://github.com/Colile1/613_Project';

const waiting = new Map();
let nextId = 1;
const worker = new Worker(new URL('./worker.js', import.meta.url), { type: 'module' });

function node(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text) el.textContent = text;
  return el;
}

const screen = node('div', 'boot');
const list = node('ol', 'boot-steps');
const note = node('p', 'boot-note', 'Everything runs on your device. Nothing you do here is sent to a server.');
screen.setAttribute('role', 'status');
const box = node('div', 'boot-box');
box.append(node('h1', '', 'Can you get a stolen card past this pipeline?'),
  node('p', '', 'A real-time fraud detection pipeline: event streams, sliding windows, two fraud rules and a SQL warehouse. The first visit takes a few seconds on a fast connection and up to a minute on a slow one. After that it opens much faster, even without a connection.'), list, note);
for (const [key, label] of STEPS) { const li = node('li', '', label); li.dataset.step = key; list.append(li); }
screen.append(box);
document.body.append(screen);

function showStep(key) {
  const at = STEPS.findIndex(([k]) => k === key);
  [...list.children].forEach((li, i) => { li.className = i < at ? 'done' : i === at ? 'now' : ''; });
}

function showFailure(message) {
  note.className = 'boot-note failed';
  note.textContent = 'The demo could not start. It needs a current browser and about 6 MB of downloads. Reload the page to try again. ';
  const link = node('a', '', 'See the project on GitHub instead');
  link.href = REPO;
  note.append(link, node('span', 'boot-detail', message));
}

const ready = new Promise((resolve) => {
  worker.onmessage = ({ data }) => {
    if (data.type === 'progress') showStep(data.step);
    else if (data.type === 'failed') showFailure(data.message);
    else if (data.type === 'ready') { screen.remove(); resolve(); keepOffline(); }
    else if (data.type === 'reply') { waiting.get(data.id)(JSON.parse(data.json)); waiting.delete(data.id); }
  };
  worker.onerror = (e) => showFailure(e.message || 'The worker could not be loaded.');
});
worker.postMessage({ type: 'boot', engineUrl: new URL('engine.zip', document.baseURI).href });
document.addEventListener('visibilitychange', () => worker.postMessage({ type: 'visible', visible: !document.hidden }));

export async function call(method, path, payload) {
  await ready;
  return new Promise((resolve) => {
    waiting.set(nextId, resolve);
    worker.postMessage({ type: 'call', id: nextId++, method, path, payload: JSON.stringify(payload) });
  });
}
