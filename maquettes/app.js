// Soon Sign — logique partagée des maquettes : marque blanche, menu, barre de maquette, toast.
// shortcut: entreprises codées en dur et choix stocké dans localStorage, remplacé par l'API FastAPI au développement.
const TENANTS = {
  soon:  {key:'soon',  app:'Soon Sign',            short:'Soon Sign',       color:'#1B2FB3', mono:'S',  url:'app.soonsign.ci',       endorse:false},
  metis: {key:'metis', app:'Les Métis Sign',       short:'Les Métis',       color:'#0F6B4F', mono:'LM', url:'lesmetis.soonsign.ci',  endorse:true},
  kone:  {key:'kone',  app:'Koné & Associés Sign', short:'Koné & Associés', color:'#8C1D3A', mono:'KA', url:'sign.cabinet-kone.ci',  endorse:true},
};
const tenant = TENANTS[localStorage.getItem('tenant')] || TENANTS.soon;

const SYMBOL = (stroke = '#1B2FB3', dot = '#6E3FA3') =>
  `<svg viewBox="0 0 100 100" aria-hidden="true"><path d="M68 31C61 22 36 22 36 37C36 51 64 48 64 63C64 79 37 79 30 69" fill="none" stroke="${stroke}" stroke-width="9" stroke-linecap="round"/><circle cx="77" cy="74" r="5.5" fill="${dot}"/></svg>`;

function logoHTML(t = tenant) {
  if (t.key === 'soon') return SYMBOL();
  return `<svg viewBox="0 0 100 100" aria-hidden="true"><circle cx="50" cy="50" r="50" fill="${t.color}"/><text x="50" y="50" dy=".35em" text-anchor="middle" font-family="Schibsted Grotesk, sans-serif" font-weight="800" font-size="${t.mono.length > 1 ? 36 : 48}" fill="#fff" letter-spacing="-1">${t.mono}</text></svg>`;
}

function applyTenant(t = tenant, root = document) {
  (root === document ? document.documentElement : root).style.setProperty('--brand', t.color);
  root.querySelectorAll('[data-t]').forEach(el => { el.textContent = t[el.dataset.t]; });
  root.querySelectorAll('[data-t-logo]').forEach(el => { el.innerHTML = logoHTML(t); });
  root.querySelectorAll('[data-t-endorse]').forEach(el => { el.hidden = !t.endorse; });
}

const I = {
  home:'<path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>',
  doc:'<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h4"/>',
  vault:'<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="12" cy="12" r="3"/><path d="M12 9V7M15 12h2"/>',
  tpl:'<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 8h8M8 12h8M8 16h5"/>',
  team:'<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0M16 4.5a3.5 3.5 0 0 1 0 7M18 14a6 6 0 0 1 3.5 6"/>',
  brand:'<circle cx="12" cy="12" r="9"/><circle cx="8.5" cy="10" r="1.3"/><circle cx="12" cy="7.5" r="1.3"/><circle cx="15.5" cy="10" r="1.3"/><path d="M12 21a2.5 2.5 0 0 1 0-5h1.5a2.5 2.5 0 0 0 2.5-2.5"/>',
  gear:'<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
  plus:'<path d="M12 5v14M5 12h14"/>',
  check:'<path d="M5 12.5l4.5 4.5L19 7"/>',
  down:'<path d="M12 4v12M6 11l6 6 6-6M5 20h14"/>',
  cam:'<path d="M4 8h3l2-3h6l2 3h3a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1z"/><circle cx="12" cy="13.5" r="3.5"/>',
  up:'<path d="M12 20V8M6 13l6-6 6 6M5 4h14"/>',
  folder:'<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  search:'<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/>',
  shield:'<path d="M12 3l8 3v6c0 4.5-3.4 8.2-8 9-4.6-.8-8-4.5-8-9V6z"/><path d="M8.5 12l2.5 2.5 4.5-5"/>',
  x:'<path d="M6 6l12 12M18 6L6 18"/>',
  lock:'<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
};
const icon = (n, extra = '') => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" ${extra}>${I[n]}</svg>`;

function renderSide() {
  const side = document.querySelector('.side[data-active]');
  if (!side) return;
  const items = [
    ['dashboard','tableau-de-bord.html','home','Tableau de bord'],
    ['vault','coffre-fort.html','vault','Coffre-fort'],
    ['tpl','#','tpl','Modèles'],
    ['team','#','team','Équipe'],
    ['brand','marque.html','brand','Marque'],
    ['gear','#','gear','Paramètres'],
  ];
  side.innerHTML = `
    <div class="tenant"><span class="logo" data-t-logo></span><span data-t="app"></span></div>
    <a class="btn" href="nouveau.html">${icon('plus')}<span>Nouveau document</span></a>
    <nav class="nav" aria-label="Menu principal">${items.map(([k, h, i, l]) =>
      `<a href="${h}" ${side.dataset.active === k ? 'aria-current="page"' : ''}>${icon(i)}<span>${l}</span></a>`).join('')}</nav>
    <div class="foot">
      <div class="storage">Stockage : 2,1 Go sur 10 Go<div class="bar"><i style="width:21%"></i></div></div>
      <div class="user"><span class="avatar">AK</span><div><b>Aïcha Kouassi</b><div class="muted small">Administratrice</div></div></div>
    </div>`;
}

function renderMockbar() {
  if (document.body.dataset.nomockbar !== undefined) return;
  const bar = document.createElement('div');
  bar.className = 'mockbar';
  bar.innerHTML = `Maquette <a href="index.html">Sommaire</a>
    <label class="sr" for="mb-t">Entreprise affichée</label>
    <select id="mb-t">${Object.values(TENANTS).map(t => `<option value="${t.key}" ${t.key === tenant.key ? 'selected' : ''}>${t.app}</option>`).join('')}</select>`;
  bar.querySelector('select').addEventListener('change', e => { localStorage.setItem('tenant', e.target.value); location.reload(); });
  document.body.append(bar);
}

function toast(msg) {
  let el = document.querySelector('.toast');
  if (!el) { el = document.createElement('div'); el.className = 'toast'; el.setAttribute('role', 'status'); document.body.append(el); }
  el.innerHTML = icon('check', 'width="18" height="18"') + msg;
  if (window.gsap) gsap.timeline().to(el, {opacity: 1, y: -6, duration: .25}).to(el, {opacity: 0, y: 0, duration: .3, delay: 2.2});
  else { el.style.opacity = 1; setTimeout(() => el.style.opacity = 0, 2500); }
}

const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;
renderSide();
applyTenant();
renderMockbar();
document.querySelectorAll('[data-icon]').forEach(el => { el.insertAdjacentHTML('afterbegin', icon(el.dataset.icon)); });
