// Runs before first paint so the page never flashes in the wrong theme, accent or transparency.
// Keep in sync with src/lib/theme.ts.
(function () {
  function read(key) {
    try {
      return localStorage.getItem(key);
    } catch {
      // Storage blocked: the defaults apply.
      return null;
    }
  }
  const root = document.documentElement;

  const choice = read('jkuhub-theme');
  const dark =
    choice === 'dark' ||
    (choice !== 'light' && window.matchMedia('(prefers-color-scheme: dark)').matches);
  root.dataset.theme = dark ? 'dark' : 'light';

  // Blue, the default, needs no attribute.
  const accent = read('jkuhub-accent');
  if (['purple', 'pink', 'orange', 'green', 'graphite'].includes(accent)) {
    root.dataset.accent = accent;
  }

  if (read('jkuhub-transparency') === 'reduced') root.dataset.transparency = 'reduced';
})();
