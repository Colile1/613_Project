// offline.js : keeps the site on the device, offers new versions, and lets the visitor install it.
import { h, icon, snackbar } from '../ui.js';

let prompt = null;
window.addEventListener('beforeinstallprompt', (e) => { e.preventDefault(); prompt = e; document.dispatchEvent(new Event('can-install')); });

function offerReload(worker) {
  document.querySelector('.snackbar.update')?.remove();
  const bar = h('div', { class: 'snackbar update', role: 'status' }, 'A new version is ready.',
    h('button', { class: 'btn text', onclick: () => { navigator.serviceWorker.addEventListener('controllerchange', () => location.reload(), { once: true }); worker.postMessage('use-new-version'); } }, 'Reload'));
  document.body.append(bar);
}

// Offers a new version once it is fully on the device and waits behind another one. On a first visit there is no other.
function watch(worker, registration) {
  const offer = () => { if (worker.state === 'installed' && registration.waiting === worker && registration.active) offerReload(worker); };
  worker.addEventListener('statechange', offer);
  offer();
}

// Called once the demo runs, so the copy never competes with the first load.
export async function keepOffline() {
  if (!('serviceWorker' in navigator)) return;
  try {
    const registration = await navigator.serviceWorker.register('sw.js');
    // The browser may have found the new version before this ran.
    const found = registration.installing || registration.waiting;
    if (found) watch(found, registration);
    registration.addEventListener('updatefound', () => watch(registration.installing, registration));
  } catch (err) { console.warn('The site could not be kept for offline use.', err); }
}

// Asks the browser not to clear saved checks when the device runs low on space.
export const keepData = () => navigator.storage?.persist?.().catch(() => false);

// A button that appears only when the browser can install the site.
export function installButton() {
  const button = h('button', { class: 'btn tonal', hidden: !prompt, onclick: async () => {
    prompt.prompt();
    if ((await prompt.userChoice).outcome === 'accepted') { button.hidden = true; snackbar('Installed. It also opens without a connection.'); }
  } }, icon('download'), 'Install this app');
  document.addEventListener('can-install', () => { button.hidden = false; });
  return button;
}
