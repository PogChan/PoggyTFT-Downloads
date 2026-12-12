const preview = document.querySelector('.preview');
const screenshot = preview.querySelector('img');
const dialog = document.querySelector('dialog');
const viewport = dialog.querySelector('.viewport');
const zoom = dialog.querySelector('.zoom');
const expand = document.querySelector('.expand');

document.querySelectorAll('.views a').forEach(view => {
  view.addEventListener('click', event => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    document.querySelector('.views [aria-current]').removeAttribute('aria-current');
    view.setAttribute('aria-current', 'true');
    screenshot.src = preview.href = view.getAttribute('href');
    screenshot.alt = view.dataset.alt;
  });
});

function setZoom(active) {
  viewport.classList.toggle('zoomed', active);
  zoom.setAttribute('aria-pressed', String(active));
  zoom.textContent = active ? 'Fit to screen' : 'Zoom in';
  viewport.scrollTo(0, 0);
}

function enlarge() {
  viewport.replaceChildren(screenshot.cloneNode());
  dialog.showModal();
  setZoom(false);
}

if (dialog.showModal) {
  expand.hidden = false;
  expand.addEventListener('click', enlarge);
  preview.addEventListener('click', event => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    enlarge();
  });
  zoom.addEventListener('click', () => setZoom(!viewport.classList.contains('zoomed')));
  dialog.addEventListener('click', event => {
    if (event.target === dialog) dialog.close();
  });
}

// Keep the GitHub release page as the fallback when the public API is unavailable.
const download = document.querySelector('header a');
const repository = 'PogChan/PoggyTFT-Downloads';
fetch('https://api.github.com/repos/' + repository + '/releases/latest', {
  credentials: 'omit', referrerPolicy: 'no-referrer', signal: AbortSignal.timeout(5000)
}).then(response => response.ok ? response.json() : null).then(release => {
  if (!release?.immutable || release.draft || release.prerelease || release.assets.length !== 1) return;
  const tag = release.tag_name;
  if (!/^v\d+\.\d+\.\d+$/.test(tag)) return;
  const file = 'PoggyTFT-Setup-x64-' + tag.slice(1) + '.msi';
  const url = 'https://github.com/' + repository + '/releases/download/' + tag + '/' + file;
  const asset = release.assets[0];
  if (asset.state !== 'uploaded' || asset.name !== file || asset.browser_download_url !== url) return;
  download.href = url;
  download.querySelector('strong').textContent = 'Download for Windows';
  document.querySelector('small').textContent = tag + ' · 64-bit Windows · Unsigned MSI';
}).catch(() => {});
