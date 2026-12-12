// kaiser-ulrich.de – kleine Helfer ohne Abhängigkeiten
document.addEventListener('DOMContentLoaded', () => {

  // Menü-Button (schmale Bildschirme)
  const toggle = document.querySelector('.nav-toggle');
  const nav = document.getElementById('hauptnavigation');
  if (toggle && nav) {
    toggle.addEventListener('click', () => {
      const open = nav.classList.toggle('is-open');
      toggle.setAttribute('aria-expanded', String(open));
    });
  }

  // Aktiven Eintrag der waagerechten Bereichsnavigation (Handy) sichtbar scrollen
  const current = document.querySelector('.subnav li a[aria-current]');
  const list = current && current.closest('ul');
  if (list && list.scrollWidth > list.clientWidth) {
    list.scrollLeft = current.offsetLeft - (list.clientWidth - current.offsetWidth) / 2;
  }

  // Externe Links und PDFs im neuen Tab öffnen
  document.querySelectorAll('.content a[href]').forEach(a => {
    const href = a.getAttribute('href');
    if (/^https?:\/\//.test(href) && !href.startsWith(location.origin) || /\.pdf$/i.test(href)) {
      a.target = '_blank';
      a.rel = 'noopener';
    }
  });

  // Listen umkehren (Lebenslauf, Vorträge, Fortbildungen)
  document.querySelectorAll('.reversible').forEach(box => {
    const button = box.querySelector('.reverse-button');
    const ol = box.querySelector('ol');
    if (!button || !ol) return;
    button.hidden = false;
    button.addEventListener('click', () => {
      [...ol.children].reverse().forEach(li => ol.appendChild(li));
      button.classList.toggle('is-reversed');
    });
  });

  // Bilder vergrößern (Galerien mit data-lightbox)
  const galleries = document.querySelectorAll('[data-lightbox]');
  if (galleries.length && window.HTMLDialogElement) {
    const dialog = document.createElement('dialog');
    dialog.className = 'lightbox';
    dialog.innerHTML = '<button type="button" class="lightbox__close" aria-label="Schließen">×</button><img alt="">';
    document.body.appendChild(dialog);
    const img = dialog.querySelector('img');
    dialog.addEventListener('click', () => dialog.close());
    galleries.forEach(g => g.querySelectorAll('a').forEach(a => {
      a.addEventListener('click', event => {
        event.preventDefault();
        img.src = a.href;
        img.alt = a.querySelector('img')?.alt || '';
        dialog.showModal();
      });
    }));
  }

  // YouTube erst nach Klick laden (Datenschutz)
  document.querySelectorAll('[data-youtube]').forEach(fig => {
    const link = fig.querySelector('.yt-consent');
    if (!link) return;
    link.addEventListener('click', event => {
      event.preventDefault();
      const iframe = document.createElement('iframe');
      iframe.src = fig.dataset.youtube + '?autoplay=1';
      iframe.title = fig.dataset.title || 'YouTube-Video';
      iframe.allow = 'autoplay; fullscreen; picture-in-picture';
      iframe.allowFullscreen = true;
      fig.replaceChildren(iframe);
    });
  });

  // E-Mail-Adressen erst im Browser zusammensetzen (Schutz vor Adresssammlern)
  document.querySelectorAll('[data-mail-user]').forEach(el => {
    const address = el.dataset.mailUser + '@' + el.dataset.mailDomain;
    const a = document.createElement('a');
    a.href = 'mailto:' + address;
    a.textContent = address;
    el.replaceWith(a);
  });

  // Semesterauswahl (Unterricht)
  const select = document.getElementById('semester-wahl');
  if (select) {
    select.closest('.semester-select').hidden = false;
    const show = id => document.querySelectorAll('.semester').forEach(s => { s.hidden = s.id !== id; });
    select.addEventListener('change', () => {
      show(select.value);
      history.replaceState(null, '', '#' + select.value);
    });
    const fromHash = location.hash.slice(1);
    if (fromHash && document.getElementById(fromHash)) {
      select.value = fromHash;
      show(fromHash);
    }
  }
});
