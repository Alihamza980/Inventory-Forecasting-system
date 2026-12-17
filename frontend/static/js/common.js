/* Shared helpers: API client, formatting, toasts, dialogs, pagination, charts */
const BODY = document.body;
const ROLE = BODY.dataset.role || '';
const CURRENCY = BODY.dataset.currency || '$';
const IS_ADMIN = ROLE === 'admin';
const IS_STAFF = ROLE === 'admin' || ROLE === 'inventory_manager';

/* ---------- formatting ---------- */
function esc(v) {
  return String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}
const fmtMoney = n => CURRENCY + Number(n || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const fmtNum = (n, d = 0) => Number(n || 0).toLocaleString(undefined, { maximumFractionDigits: d });
const fmtDateTime = s => s ? new Date(s).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' }) : '-';
function fmtDay(s) {            // 'YYYY-MM-DD' -> local date without timezone shift
  if (!s) return '-';
  const [y, m, d] = String(s).slice(0, 10).split('-').map(Number);
  return new Date(y, m - 1, d).toLocaleDateString(undefined, { day: 'numeric', month: 'short' });
}
const todayISO = () => { const d = new Date(); return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10); };
const daysAgoISO = n => { const d = new Date(); d.setDate(d.getDate() - n); return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10); };
const debounce = (fn, ms = 300) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };

const STATUS_BADGES = {
  in_stock: ['success', 'In stock'], low_stock: ['warning', 'Low stock'], out_of_stock: ['danger', 'Out of stock'],
  pending: ['warning', 'Pending'], received: ['success', 'Received'], cancelled: ['secondary', 'Cancelled'],
  ok: ['success', 'OK'], reorder: ['warning', 'Reorder'], urgent: ['danger', 'Urgent'], overstock: ['info', 'Overstock'],
  admin: ['danger', 'Admin'], inventory_manager: ['primary', 'Inventory manager'], sales_employee: ['info', 'Sales employee'],
  sale: ['primary', 'Sale'], purchase: ['success', 'Purchase'], adjustment: ['warning', 'Adjustment'], return: ['secondary', 'Return'],
};
function badge(key, label) {
  const [color, text] = STATUS_BADGES[key] || ['secondary', key];
  return `<span class="badge badge-status bg-${color}-subtle text-${color}-emphasis">${esc(label || text)}</span>`;
}

/* ---------- API client ---------- */
function extractError(data, status) {
  if (!data) return `Request failed (${status})`;
  const d = data.detail;
  if (typeof d === 'string') return d;
  if (Array.isArray(d)) return d.map(e => `${(e.loc || []).slice(1).join('.') || 'input'}: ${e.msg}`).join('; ');
  return `Request failed (${status})`;
}
async function api(method, url, body) {
  const opts = { method, credentials: 'same-origin', headers: {} };
  if (body !== undefined) { opts.headers['Content-Type'] = 'application/json'; opts.body = JSON.stringify(body); }
  let res;
  try { res = await fetch(url, opts); } catch (e) { throw new Error('Network error. Is the server running?'); }
  if (res.status === 401 && !location.pathname.startsWith('/login')) { location.href = '/login'; throw new Error('Session expired'); }
  let data = null;
  if ((res.headers.get('content-type') || '').includes('json')) data = await res.json();
  if (!res.ok) throw new Error(extractError(data, res.status));
  return data;
}
api.get = u => api('GET', u);
api.post = (u, b) => api('POST', u, b ?? {});
api.put = (u, b) => api('PUT', u, b);
api.del = u => api('DELETE', u);
const qs = obj => { const p = new URLSearchParams(); Object.entries(obj).forEach(([k, v]) => { if (v !== '' && v != null) p.set(k, v); }); return p.toString(); };

async function fetchAllProducts() {          // every active product (follows all pages)
  let page = 1, pages = 1, all = [];
  do {
    const d = await api.get('/api/products?' + qs({ sort: 'name', page, page_size: 100 }));
    all = all.concat(d.items); pages = d.pages; page++;
  } while (page <= pages);
  return all;
}

/* ---------- UI helpers ---------- */
function toast(message, type = 'success') {
  const icon = { success: 'check-circle', danger: 'exclamation-octagon', warning: 'exclamation-triangle', info: 'info-circle' }[type] || 'info-circle';
  const el = document.createElement('div');
  el.className = `toast align-items-center text-bg-${type} border-0`;
  el.innerHTML = `<div class="d-flex"><div class="toast-body"><i class="bi bi-${icon} me-2"></i>${esc(message)}</div>
    <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast"></button></div>`;
  document.getElementById('toasts').appendChild(el);
  const t = new bootstrap.Toast(el, { delay: type === 'danger' ? 6000 : 3500 });
  el.addEventListener('hidden.bs.toast', () => el.remove());
  t.show();
}
const toastError = e => toast(e.message || String(e), 'danger');

function confirmBox(message, okLabel = 'Confirm') {
  return new Promise(resolve => {
    const modalEl = document.getElementById('confirmModal');
    const modal = bootstrap.Modal.getOrCreateInstance(modalEl);
    document.getElementById('confirmText').textContent = message;
    const ok = document.getElementById('confirmOk');
    ok.textContent = okLabel;
    let answered = false;
    const done = v => { if (answered) return; answered = true; ok.onclick = null; resolve(v); };
    ok.onclick = () => { done(true); modal.hide(); };
    modalEl.addEventListener('hidden.bs.modal', () => done(false), { once: true });
    modal.show();
  });
}

function getModal(id) { return bootstrap.Modal.getOrCreateInstance(document.getElementById(id)); }
function spinnerRow(cols) { return `<tr><td colspan="${cols}"><div class="spinner-wrap"><div class="spinner-border spinner-border-sm text-primary"></div></div></td></tr>`; }
function emptyRow(cols, text = 'No records found', icon = 'inbox') {
  return `<tr><td colspan="${cols}"><div class="empty-state"><i class="bi bi-${icon}"></i>${esc(text)}</div></td></tr>`;
}
async function withButton(btn, fn) {          // disable a button while an async job runs
  const html = btn.innerHTML; btn.disabled = true;
  btn.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span>Working...';
  try { return await fn(); } finally { btn.disabled = false; btn.innerHTML = html; }
}

function renderPagination(container, page, pages, total, onChange) {
  const el = typeof container === 'string' ? document.getElementById(container) : container;
  if (!el) return;
  if (pages <= 1) { el.innerHTML = `<small class="text-muted">${fmtNum(total)} record${total === 1 ? '' : 's'}</small>`; return; }
  const items = [];
  const add = (p, label, disabled = false, active = false) =>
    items.push(`<li class="page-item ${disabled ? 'disabled' : ''} ${active ? 'active' : ''}"><a class="page-link" href="#" data-p="${p}">${label}</a></li>`);
  add(page - 1, '&laquo;', page <= 1);
  const start = Math.max(1, page - 2), end = Math.min(pages, page + 2);
  if (start > 1) { add(1, '1'); if (start > 2) add(page, '&hellip;', true); }
  for (let p = start; p <= end; p++) add(p, p, false, p === page);
  if (end < pages) { if (end < pages - 1) add(page, '&hellip;', true); add(pages, pages); }
  add(page + 1, '&raquo;', page >= pages);
  el.innerHTML = `<div class="d-flex justify-content-between align-items-center flex-wrap gap-2">
    <small class="text-muted">${fmtNum(total)} records &middot; page ${page} of ${pages}</small>
    <ul class="pagination pagination-sm mb-0">${items.join('')}</ul></div>`;
  el.querySelectorAll('a.page-link').forEach(a => a.addEventListener('click', e => {
    e.preventDefault();
    const p = Number(a.dataset.p);
    if (p >= 1 && p <= pages && p !== page) onChange(p);
  }));
}

/* ---------- charts ---------- */
const _charts = {};
const PALETTE = ['#4f46e5', '#06b6d4', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6', '#ec4899', '#64748b'];
function drawChart(canvasId, config) {
  if (_charts[canvasId]) _charts[canvasId].destroy();
  const ctx = document.getElementById(canvasId);
  if (!ctx) return null;
  config.options = Object.assign({ responsive: true, maintainAspectRatio: false }, config.options || {});
  _charts[canvasId] = new Chart(ctx, config);
  return _charts[canvasId];
}
Chart.defaults.font.family = '"Segoe UI", system-ui, sans-serif';
Chart.defaults.plugins.legend.labels.usePointStyle = true;
const IS_DARK = document.documentElement.getAttribute('data-bs-theme') === 'dark';
if (IS_DARK) { Chart.defaults.color = '#cbd5e1'; Chart.defaults.borderColor = 'rgba(255,255,255,.09)'; }

function thumb(url, size) {                 // small product picture or placeholder icon
  return url ? `<img class="thumb" src="${esc(url)}" alt="" loading="lazy">`
             : '<span class="thumb-ph"><i class="bi bi-image"></i></span>';
}
function marginBadge(m) {
  const c = m >= 35 ? 'success' : m >= 15 ? 'warning' : 'danger';
  return `<span class="badge badge-status margin-pill bg-${c}-subtle text-${c}-emphasis">${fmtNum(m, 1)}%</span>`;
}

/* ---------- shell wiring (sidebar, logout, change password) ---------- */
(function () {
  const sidebar = document.getElementById('sidebar'), backdrop = document.getElementById('sidebarBackdrop');
  const toggle = open => { sidebar.classList.toggle('open', open); backdrop.classList.toggle('show', open); };
  document.getElementById('menuBtn')?.addEventListener('click', () => toggle(!sidebar.classList.contains('open')));
  backdrop?.addEventListener('click', () => toggle(false));

  const themeIcon = document.getElementById('themeIcon');
  if (themeIcon) themeIcon.className = 'bi ' + (IS_DARK ? 'bi-sun' : 'bi-moon-stars');
  document.getElementById('themeBtn')?.addEventListener('click', () => {
    try { localStorage.setItem('si-theme', IS_DARK ? 'light' : 'dark'); } catch (e) { /* ignore */ }
    location.reload();                      // charts pick up the new colours on reload
  });

  document.getElementById('logoutBtn')?.addEventListener('click', async () => {
    try { await api.post('/api/auth/logout'); } catch (e) { /* ignore */ }
    location.href = '/login';
  });

  document.getElementById('pwdForm')?.addEventListener('submit', async e => {
    e.preventDefault();
    try {
      await api.post('/api/auth/change-password', {
        current_password: document.getElementById('pwdCurrent').value,
        new_password: document.getElementById('pwdNew').value });
      toast('Password updated');
      getModal('pwdModal').hide(); e.target.reset();
    } catch (err) { toastError(err); }
  });
})();
