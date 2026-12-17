(function () {
  const st = { page: 1 };
  const tbody = document.getElementById('tbody');
  const ACTION_COLORS = { login: 'success', logout: 'secondary', login_failed: 'danger', create: 'success', update: 'primary', delete: 'danger',
    adjust_stock: 'warning', sale: 'info', return: 'warning', purchase_create: 'success', purchase_receive: 'success', purchase_cancel: 'secondary',
    train_model: 'primary', generate_forecast: 'primary', password_change: 'warning', import_sales: 'info', upload_image: 'info', delete_image: 'secondary', seed: 'secondary' };

  function fmtDetails(d) {
    if (d == null) return '<span class="text-muted">-</span>';
    if (typeof d !== 'object') return esc(d);
    return Object.entries(d).map(([k, v]) => {
      if (Array.isArray(v) && v.length === 2) return `<div><b>${esc(k)}</b>: <span class="old">${esc(v[0] ?? '-')}</span> &rarr; ${esc(v[1] ?? '-')}</div>`;
      return `<div><b>${esc(k)}</b>: ${esc(typeof v === 'object' ? JSON.stringify(v) : v)}</div>`;
    }).join('');
  }

  async function load() {
    tbody.innerHTML = spinnerRow(6);
    try {
      const d = await api.get('/api/audit?' + qs({ entity: fEntity.value, action: fAction.value, start: fFrom.value, end: fTo.value, q: fQ.value.trim(), page: st.page, page_size: 20 }));
      tbody.innerHTML = d.items.length ? d.items.map(l => `<tr>
        <td class="text-nowrap">${fmtDateTime(l.created_at)}</td><td>${esc(l.user_name)}</td>
        <td><span class="badge badge-status bg-${ACTION_COLORS[l.action] || 'secondary'}-subtle text-${ACTION_COLORS[l.action] || 'secondary'}-emphasis">${esc(l.action.replace(/_/g, ' '))}</span></td>
        <td>${esc(l.entity)}${l.entity_id ? ' #' + l.entity_id : ''}</td><td class="audit-details">${fmtDetails(l.details)}</td><td><small class="text-muted">${esc(l.ip_address || '')}</small></td></tr>`).join('')
        : emptyRow(6, 'No log entries match', 'shield-check');
      renderPagination('pager', d.page, d.pages, d.total, p => { st.page = p; load(); });
    } catch (e) { tbody.innerHTML = emptyRow(6, e.message); }
  }
  [fEntity, fAction, fFrom, fTo].forEach(el => el.addEventListener('change', () => { st.page = 1; load(); }));
  fQ.addEventListener('input', debounce(() => { st.page = 1; load(); }));
  fReset.addEventListener('click', () => { [fEntity, fAction, fFrom, fTo, fQ].forEach(el => el.value = ''); st.page = 1; load(); });

  api.get('/api/audit/options').then(o => {
    fEntity.insertAdjacentHTML('beforeend', o.entities.map(e => `<option>${esc(e)}</option>`).join(''));
    fAction.insertAdjacentHTML('beforeend', o.actions.map(a => `<option value="${esc(a)}">${esc(a.replace(/_/g, ' '))}</option>`).join(''));
  }).catch(toastError);
  load();
})();
