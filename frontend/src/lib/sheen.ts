// The pointer sheen on glass (.glass, .card in app.css): tells the surface under the pointer where
// the pointer is, as --mx and --my relative to its border box. The CSS does the rest, and turns it
// off for reduced motion and reduced transparency.

const SURFACES = '.glass, .card';

/** Starts following the pointer where there is a fine one that hovers; returns the stop. */
export function startSheen(): () => void {
  if (!window.matchMedia('(hover: hover) and (pointer: fine)').matches) return () => {};
  let frame = 0;
  let last: PointerEvent | null = null;

  // At most once per frame, however often the pointer moves.
  const update = (): void => {
    frame = 0;
    const target = last?.target;
    if (!last || !(target instanceof Element)) return;
    const surface = target.closest<HTMLElement>(SURFACES);
    if (!surface) return;
    const box = surface.getBoundingClientRect();
    surface.style.setProperty('--mx', `${Math.round(last.clientX - box.left)}px`);
    surface.style.setProperty('--my', `${Math.round(last.clientY - box.top)}px`);
  };

  const onMove = (event: PointerEvent): void => {
    last = event;
    if (frame === 0) frame = requestAnimationFrame(update);
  };

  document.addEventListener('pointermove', onMove, { passive: true });
  return () => {
    document.removeEventListener('pointermove', onMove);
    cancelAnimationFrame(frame);
  };
}
