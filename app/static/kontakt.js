'use strict';
// Gjør adressen på personvernsiden om til en vanlig e-postlenke. Uten JavaScript står den skrevet med ord.
{
  const el = document.getElementById('kontakt');
  if (el) {
    const address = el.textContent.replace(/ \(krøllalfa\) /g, '@').replace(/ \(punktum\) /g, '.');
    const a = document.createElement('a');
    a.href = 'mailto:' + address; a.textContent = address;
    el.replaceChildren(a);
  }
}
