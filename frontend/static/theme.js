// Runs before first paint so the page never flashes in the wrong theme.
// Keep in sync with src/lib/theme.ts.
(function () {
  let choice = null;
  try {
    choice = localStorage.getItem('jkuhub-theme');
  } catch {
    // Storage blocked: follow the system setting.
  }
  const dark =
    choice === 'dark' ||
    (choice !== 'light' && window.matchMedia('(prefers-color-scheme: dark)').matches);
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
})();
