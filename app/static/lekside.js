'use strict';
// Lekesidene: leken kan spilles rett på siden, med de samme tekstene som i appen. Her finnes ingen gruppe, så det
// blir ingen navn å velge mellom og ingen konfetti. Uten skript står alt likevel i siden.
{
  const el = document.getElementById('spill');
  if (el && window.SharePintLeker) {
    window.SharePintLeker.mount(el, {
      only: el.dataset.game, app: false, names: () => [], party: () => {},
      calm: () => matchMedia('(prefers-reduced-motion: reduce)').matches,
    });
  }
}
