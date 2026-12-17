(function () {
  const st = { page: 1 };
  let products = [];

  /* ---------- list ---------- */
  async function load() {
    listBody.innerHTML = spinnerRow(6);
    try {
      const d = await api.get('/api/purchases?' + qs({ status: pfStatus.value, page: st.page, page_size: 10 }));
      listBody.innerHTML = d.items.length ? d.items.map(p => `<tr><td>#${p.purchase_id}</td><td>${fmtDateTime(p.purchase_date)}</td><td>${esc(p.supplier_name)}</td>
        <td class="text-end fw-semibold">${fmtMoney(p.total_amount)}</td><td>${badge(p.status)}</td>
        <td class="text-end"><button class="btn btn-sm btn-outline-secondary" data-view="${p.purchase_id}" title="Details"><i class="bi bi-eye"></i></button>
        ${p.status === 'pending' ? ` <button class="btn btn-sm btn-success" data-recv="${p.purchase_id}"><i class="bi bi-box-arrow-in-down me-1"></i>Receive</button>
        <button class="btn btn-sm btn-outline-danger" data-cancel="${p.purchase_id}">Cancel</button>` : ''}</td></tr>`).join('') : emptyRow(6, 'No purchases found', 'bag');
      renderPagination('listPager', d.page, d.pages, d.total, p => { st.page = p; load(); });
    } catch (e) { listBody.innerHTML = emptyRow(6, e.message); }
  }
  pfStatus.addEventListener('change', () => { st.page = 1; load(); });

  listBody.addEventListener('click', async e => {
    const v = e.target.closest('[data-view]'), r = e.target.closest('[data-recv]'), c = e.target.closest('[data-cancel]');
    try {
      if (v) {
        const p = await api.get('/api/purchases/' + v.dataset.view);
        poTitle.textContent = `Purchase #${p.purchase_id} - ${p.supplier_name}`;
        poBody.innerHTML = `<div class="mb-2">${badge(p.status)} <span class="text-muted ms-2">${fmtDateTime(p.purchase_date)}</span></div>
          <table class="table table-sm"><thead><tr><th>Product</th><th class="text-end">Qty</th><th class="text-end">Unit cost</th><th class="text-end">Subtotal</th></tr></thead><tbody>
          ${p.items.map(i => `<tr><td>${esc(i.product_name)} <small class="text-muted">${esc(i.sku)}</small></td><td class="text-end">${i.quantity}</td><td class="text-end">${fmtMoney(i.unit_cost)}</td><td class="text-end">${fmtMoney(i.quantity * i.unit_cost)}</td></tr>`).join('')}
          </tbody><tfoot><tr><th colspan="3" class="text-end">Total</th><th class="text-end">${fmtMoney(p.total_amount)}</th></tr></tfoot></table>`;
        getModal('poModal').show();
      } else if (r) {
        if (!await confirmBox('Mark this purchase as received? Stock will be increased.', 'Receive')) return;
        await api.post(`/api/purchases/${r.dataset.recv}/receive`); toast('Purchase received - stock updated'); load();
      } else if (c) {
        if (!await confirmBox('Cancel this purchase order?', 'Cancel order')) return;
        await api.post(`/api/purchases/${c.dataset.cancel}/cancel`); toast('Purchase cancelled'); load();
      }
    } catch (err) { toastError(err); }
  });

  /* ---------- create ---------- */
  const optionsHtml = () => '<option value="">Select product...</option>' + products.map(p => `<option value="${p.product_id}" data-cost="${p.purchase_price}">${esc(p.product_name)} (${esc(p.sku)})</option>`).join('');
  function addLine(prefill) {
    const tr = document.createElement('tr');
    tr.innerHTML = `<td><select class="form-select form-select-sm l-prod">${optionsHtml()}</select></td>
      <td><input type="number" min="1" class="form-control form-control-sm l-qty" value="${prefill?.qty || 10}"></td>
      <td><input type="number" min="0" step="0.01" class="form-control form-control-sm l-cost" value="${prefill?.cost ?? ''}"></td>
      <td class="text-end l-sub fw-semibold">${fmtMoney(0)}</td><td class="text-end"><button class="btn btn-sm btn-link text-danger l-rm"><i class="bi bi-x-lg"></i></button></td>`;
    lineBody.appendChild(tr);
    if (prefill?.id) tr.querySelector('.l-prod').value = prefill.id;
    recalc();
  }
  function recalc() {
    let total = 0;
    lineBody.querySelectorAll('tr').forEach(tr => {
      const sub = (parseFloat(tr.querySelector('.l-qty').value) || 0) * (parseFloat(tr.querySelector('.l-cost').value) || 0);
      tr.querySelector('.l-sub').textContent = fmtMoney(sub); total += sub;
    });
    poTotal.textContent = fmtMoney(total);
  }
  lineBody.addEventListener('input', recalc);
  lineBody.addEventListener('change', e => {
    if (e.target.classList.contains('l-prod')) {
      const opt = e.target.selectedOptions[0];
      e.target.closest('tr').querySelector('.l-cost').value = opt?.dataset.cost ?? '';
      recalc();
    }
  });
  lineBody.addEventListener('click', e => { if (e.target.closest('.l-rm')) { e.target.closest('tr').remove(); recalc(); } });
  document.getElementById("addLine").addEventListener('click', () => addLine());

  savePo.addEventListener('click', async () => {
    if (!pSupplier.value) { toast('Select a supplier', 'warning'); return; }
    const items = [], seen = new Set();
    for (const tr of lineBody.querySelectorAll('tr')) {
      const pid = Number(tr.querySelector('.l-prod').value), qty = parseInt(tr.querySelector('.l-qty').value, 10), cost = parseFloat(tr.querySelector('.l-cost').value);
      if (!pid) { toast('Choose a product on every line', 'warning'); return; }
      if (seen.has(pid)) { toast('Each product can only appear once', 'warning'); return; }
      if (!(qty > 0) || !(cost >= 0)) { toast('Enter a valid quantity and unit cost', 'warning'); return; }
      seen.add(pid); items.push({ product_id: pid, quantity: qty, unit_cost: cost });
    }
    if (!items.length) { toast('Add at least one line', 'warning'); return; }
    try {
      await withButton(savePo, async () => {
        const p = await api.post('/api/purchases', { supplier_id: Number(pSupplier.value), items, receive_now: pReceiveNow.checked });
        toast(`Purchase #${p.purchase_id} created`);
        lineBody.innerHTML = ''; addLine(); pReceiveNow.checked = false;
        document.querySelector('[data-bs-target="#tabList"]').click(); load();
      });
    } catch (err) { toastError(err); }
  });

  /* ---------- bootstrap data ---------- */
  (async function init() {
    try {
      const [sups, allProducts] = await Promise.all([api.get('/api/suppliers'), fetchAllProducts()]);
      pSupplier.insertAdjacentHTML('beforeend', sups.map(s => `<option value="${s.supplier_id}">${esc(s.supplier_name)}</option>`).join(''));
      products = allProducts;
      // preselect from forecasting page links: /purchases?supplier=ID&product=ID&qty=N
      const q = new URLSearchParams(location.search);
      addLine(q.get('product') ? { id: Number(q.get('product')), qty: Number(q.get('qty') || 10),
        cost: products.find(p => p.product_id == q.get('product'))?.purchase_price } : undefined);
      if (q.get('supplier')) pSupplier.value = q.get('supplier');
      if (q.get('product')) document.querySelector('[data-bs-target="#tabCreate"]').click();
    } catch (e) { toastError(e); }
    load();
  })();
})();
