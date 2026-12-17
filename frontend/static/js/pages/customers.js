(function () {
  const st = { page: 1, editingId: null };
  const tbody = document.getElementById('tbody');

  async function load() {
    tbody.innerHTML = spinnerRow(6);
    try {
      const d = await api.get('/api/customers?' + qs({ q: cSearch.value.trim(), page: st.page, page_size: 10 }));
      tbody.innerHTML = d.items.length ? d.items.map(c => `<tr>
        <td><div class="fw-semibold">${esc(c.full_name)}</div><small class="text-muted">${esc(c.address || '')}</small></td>
        <td>${esc(c.phone || '-')}</td><td>${esc(c.email || '-')}</td>
        <td class="text-end">${fmtNum(c.orders)}</td><td class="text-end fw-semibold">${fmtMoney(c.total_spent)}</td>
        <td class="text-end"><button class="btn btn-sm btn-outline-secondary" data-view="${c.customer_id}" title="History"><i class="bi bi-clock-history"></i></button>
          <button class="btn btn-sm btn-outline-primary" data-edit='${esc(JSON.stringify(c))}' title="Edit"><i class="bi bi-pencil"></i></button>
          ${IS_ADMIN ? `<button class="btn btn-sm btn-outline-danger" data-del="${c.customer_id}" data-name="${esc(c.full_name)}" title="Delete"><i class="bi bi-trash"></i></button>` : ''}</td></tr>`).join('')
        : emptyRow(6, 'No customers found', 'people');
      renderPagination('pager', d.page, d.pages, d.total, p => { st.page = p; load(); });
    } catch (e) { tbody.innerHTML = emptyRow(6, e.message); }
  }
  cSearch.addEventListener('input', debounce(() => { st.page = 1; load(); }));

  function openForm(c) {
    st.editingId = c ? c.customer_id : null;
    modalTitle.textContent = c ? 'Edit customer' : 'Add customer';
    cName.value = c?.full_name || ''; cPhone.value = c?.phone || ''; cEmail.value = c?.email || ''; cAddress.value = c?.address || '';
    custForm.classList.remove('was-validated'); getModal('custModal').show();
  }
  addBtn.addEventListener('click', () => openForm());

  custForm.addEventListener('submit', async e => {
    e.preventDefault(); custForm.classList.add('was-validated');
    if (!custForm.checkValidity()) return;
    const body = { full_name: cName.value.trim(), phone: cPhone.value.trim() || null, email: cEmail.value.trim() || null, address: cAddress.value.trim() || null };
    try {
      if (st.editingId) await api.put('/api/customers/' + st.editingId, body); else await api.post('/api/customers', body);
      getModal('custModal').hide(); toast('Customer saved'); load();
    } catch (err) { toastError(err); }
  });

  tbody.addEventListener('click', async e => {
    const v = e.target.closest('[data-view]'), ed = e.target.closest('[data-edit]'), del = e.target.closest('[data-del]');
    try {
      if (ed) openForm(JSON.parse(ed.dataset.edit));
      else if (del) {
        if (!await confirmBox(`Delete customer "${del.dataset.name}"? Their past sales are kept as walk-in sales.`, 'Delete')) return;
        await api.del('/api/customers/' + del.dataset.del); toast('Customer deleted'); load();
      } else if (v) {
        const c = await api.get('/api/customers/' + v.dataset.view);
        dTitle.textContent = c.full_name;
        dBody.innerHTML = `<div class="row g-3 mb-3">
          ${[['Orders', fmtNum(c.orders)], ['Total spent', fmtMoney(c.total_spent)], ['Average order', fmtMoney(c.average_order)], ['Last purchase', c.last_purchase ? fmtDateTime(c.last_purchase) : '-']]
            .map(([l, v2]) => `<div class="col-6 col-md-3"><div class="text-muted small">${l}</div><div class="fw-bold">${v2}</div></div>`).join('')}</div>
          <div class="text-muted small mb-3">${esc(c.phone || '')} ${c.email ? '&middot; ' + esc(c.email) : ''} ${c.address ? '&middot; ' + esc(c.address) : ''}</div>
          <div class="row g-3"><div class="col-md-6"><h6>Recent purchases</h6>
            <table class="table table-sm"><tbody>${c.recent_sales.length ? c.recent_sales.map(s => `<tr><td>#${s.sale_id}</td><td>${fmtDateTime(s.date)}</td><td class="text-end">${fmtMoney(s.total)}</td></tr>`).join('') : '<tr><td class="text-muted">No purchases yet</td></tr>'}</tbody></table></div>
          <div class="col-md-6"><h6>Favourite products</h6>
            <table class="table table-sm"><tbody>${c.top_products.length ? c.top_products.map(p => `<tr><td>${esc(p.name)}</td><td class="text-end">${p.units} pcs</td><td class="text-end">${fmtMoney(p.spent)}</td></tr>`).join('') : '<tr><td class="text-muted">-</td></tr>'}</tbody></table></div></div>`;
        getModal('detailModal').show();
      }
    } catch (err) { toastError(err); }
  });
  load();
})();
