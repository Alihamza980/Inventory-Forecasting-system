(function () {
  const st = { page: 1, txPage: 1, adjId: null };

  /* ---------- stock levels ---------- */
  async function loadStock() {
    stockBody.innerHTML = spinnerRow(7);
    try {
      const d = await api.get('/api/products?' + qs({ q: sSearch.value.trim(), status: sStatus.value, sort: 'stock_asc', page: st.page, page_size: 12 }));
      stockBody.innerHTML = d.items.length ? d.items.map(p => `<tr><td><code>${esc(p.sku)}</code></td><td class="fw-semibold">${esc(p.product_name)}</td>
        <td>${esc(p.category_name || '-')}</td><td class="text-end fw-semibold">${fmtNum(p.current_stock)}</td><td class="text-end">${fmtNum(p.minimum_stock)}</td>
        <td>${badge(p.stock_status)}</td><td class="text-end"><button class="btn btn-sm btn-outline-primary" data-adj='${esc(JSON.stringify({ id: p.product_id, name: p.product_name, stock: p.current_stock }))}'>
        <i class="bi bi-sliders me-1"></i>Adjust</button></td></tr>`).join('') : emptyRow(7, 'No products found', 'box');
      renderPagination('stockPager', d.page, d.pages, d.total, p => { st.page = p; loadStock(); });
    } catch (e) { stockBody.innerHTML = emptyRow(7, e.message); }
  }
  sSearch.addEventListener('input', debounce(() => { st.page = 1; loadStock(); }));
  sStatus.addEventListener('change', () => { st.page = 1; loadStock(); });

  stockBody.addEventListener('click', e => {
    const b = e.target.closest('[data-adj]'); if (!b) return;
    const d = JSON.parse(b.dataset.adj);
    st.adjId = d.id; adjName.textContent = d.name; adjCurrent.textContent = d.stock;
    adjQty.value = ''; adjReason.value = ''; adjForm.classList.remove('was-validated');
    getModal('adjModal').show();
  });
  adjForm.addEventListener('submit', async e => {
    e.preventDefault(); adjForm.classList.add('was-validated');
    if (!adjForm.checkValidity() || Number(adjQty.value) === 0) { toast('Enter a non-zero quantity and a reason', 'warning'); return; }
    try {
      await api.post('/api/inventory/adjust', { product_id: st.adjId, quantity_change: parseInt(adjQty.value, 10), reason: adjReason.value.trim() });
      getModal('adjModal').hide(); toast('Stock adjusted'); loadStock(); loadAlerts(); loadTx();
    } catch (err) { toastError(err); }
  });

  /* ---------- alerts ---------- */
  async function loadAlerts() {
    try {
      const a = await api.get('/api/inventory/alerts');
      const li = (p, cls) => `<li class="list-group-item d-flex justify-content-between align-items-center"><div><div class="fw-semibold">${esc(p.product_name)}</div>
        <small class="text-muted">${esc(p.sku)} &middot; ${esc(p.supplier_name || 'no supplier')}</small></div>
        <span class="badge text-bg-${cls}">${p.current_stock} / min ${p.minimum_stock}</span></li>`;
      outList.innerHTML = a.out_of_stock.length ? a.out_of_stock.map(p => li(p, 'danger')).join('') : '<li class="list-group-item text-muted">Nothing is out of stock</li>';
      lowList.innerHTML = a.low_stock.length ? a.low_stock.map(p => li(p, 'warning')).join('') : '<li class="list-group-item text-muted">No low-stock products</li>';
      const n = a.out_of_stock.length + a.low_stock.length;
      alertCount.textContent = n; alertCount.classList.toggle('d-none', n === 0);
    } catch (e) { toastError(e); }
  }

  /* ---------- slow moving ---------- */
  async function loadSlow() {
    slowBody.innerHTML = spinnerRow(7);
    try {
      const rows = await api.get('/api/inventory/slow-moving');
      slowBody.innerHTML = rows.length ? rows.map(r => `<tr><td><code>${esc(r.sku)}</code></td><td class="fw-semibold">${esc(r.product_name)}</td><td>${esc(r.category_name || '-')}</td>
        <td class="text-end">${fmtNum(r.current_stock)}</td><td class="text-end">${fmtNum(r.units_sold)}</td>
        <td class="text-end">${r.days_of_cover == null ? '<span class="text-danger">no sales</span>' : fmtNum(r.days_of_cover) + ' d'}</td>
        <td class="text-end">${fmtMoney(r.stock_value)}</td></tr>`).join('') : emptyRow(7, 'No slow-moving products detected', 'emoji-smile');
    } catch (e) { slowBody.innerHTML = emptyRow(7, e.message); }
  }

  /* ---------- transactions ---------- */
  async function loadTx() {
    txBody.innerHTML = spinnerRow(6);
    try {
      const d = await api.get('/api/inventory/transactions?' + qs({ type: txType.value, page: st.txPage, page_size: 15 }));
      txBody.innerHTML = d.items.length ? d.items.map(t => `<tr><td>${fmtDateTime(t.transaction_date)}</td><td>${esc(t.product_name)} <small class="text-muted">${esc(t.sku)}</small></td>
        <td>${badge(t.transaction_type)}</td><td class="text-end fw-semibold ${t.quantity < 0 ? 'text-danger' : 'text-success'}">${t.quantity > 0 ? '+' : ''}${t.quantity}</td>
        <td>${t.reference_id ? '#' + t.reference_id : '-'}</td><td>${esc(t.notes || '')}</td></tr>`).join('') : emptyRow(6, 'No transactions');
      renderPagination('txPager', d.page, d.pages, d.total, p => { st.txPage = p; loadTx(); });
    } catch (e) { txBody.innerHTML = emptyRow(6, e.message); }
  }
  txType.addEventListener('change', () => { st.txPage = 1; loadTx(); });

  document.querySelector('[data-bs-target="#tabSlow"]').addEventListener('shown.bs.tab', loadSlow);
  document.querySelector('[data-bs-target="#tabTx"]').addEventListener('shown.bs.tab', loadTx);
  loadStock(); loadAlerts();
})();
