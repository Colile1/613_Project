// focus.js : keyboard access for shared components - scrolling boxes, clickable rows and dialogs.

// A box can be reached with Tab only while it has more content than it shows, so short tables add no extra stops.
// The table inside is watched too, because it can grow (a font arrives) while the box keeps its size.
const sizes = new ResizeObserver((entries) => entries.forEach(({ target }) => {
  const t = target.tagName === 'TABLE' ? target.parentElement : target;
  if (!t) return;
  const scrolls = t.scrollWidth > t.clientWidth || t.scrollHeight > t.clientHeight;
  if (scrolls) { t.tabIndex = 0; t.setAttribute('role', 'group'); t.setAttribute('aria-label', t.tagName === 'PRE' ? 'Text, scrolls' : 'Table, scrolls'); }
  else ['tabindex', 'role', 'aria-label'].forEach((a) => t.removeAttribute(a));
}));
export const scroller = (el) => {
  sizes.observe(el);
  if (el.firstElementChild?.tagName === 'TABLE') sizes.observe(el.firstElementChild);
  return el;
};

// Key handler for something that is clickable but not a button: Enter and Space work as a click.
export const press = (act) => (e) => {
  if (e.target !== e.currentTarget || (e.key !== 'Enter' && e.key !== ' ')) return;
  e.preventDefault();
  act(e);
};

// Shows a dialog above the page: the rest cannot be reached, Escape closes it, and focus returns to where it was.
export function showModal(back) {
  const before = document.activeElement, behind = [...document.body.children].filter((e) => !e.inert && !e.matches('.snackbar'));
  const onKey = (e) => { if (e.key === 'Escape' && [...document.querySelectorAll('.dialog-back')].at(-1) === back) { e.stopImmediatePropagation(); back.remove(); } };
  back.remove = () => {      // every way of closing a dialog ends here
    document.removeEventListener('keydown', onKey);
    behind.forEach((e) => { e.inert = false; });
    Element.prototype.remove.call(back);
    if (before?.isConnected) before.focus();
  };
  document.body.append(back);
  behind.forEach((e) => { e.inert = true; });
  document.addEventListener('keydown', onKey);
  back.querySelector('.dialog').focus();
  return back;
}
