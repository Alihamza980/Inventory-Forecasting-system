(function () {
  const cart = new Map();          // product_id -> {id,name,sku,price,stock,qty,disc}
  const st = { page: 1 };
  let customer = null;             // selected customer or null (walk-in)

  /* ---------- product picker ---------- */
  const pp = { page: 1, pages: 1 };
  const productRow = p => {
    const dis = p.current_stock <= 0 ? 'disabled' : '';
    return `<button class="list-group-item list-group-item-action d-flex justify-content-between align-items-center ${dis}" ${dis} data-add='${esc(JSON.stringify({ id: p.product_id, name: p.product_name, sku: p.sku, price: p.selling_price, stock: p.current_stock }))}'>
      <div class="d-flex align-items-center gap-2">${thumb(p.image_url)}<div><div class="fw-semibold">${esc(p.product_name)}</div><small class="text-muted">${esc(p.sku)} &middot; ${fmtMoney(p.selling_price)}</small></div></div>
      <span class="badge ${p.current_stock <= 0 ? 'text-bg-danger' : 'text-bg-light'}">${p.current_stock <= 0 ? 'Out' : p.current_stock + ' in stock'}</span></button>`;
  };
  // append=false: fresh search (page 1); append=true: "Load more" (next page)
  async function searchProducts(append = false) {
    const page = append === true ? pp.page + 1 : 1;
    try {
      const d = await api.get('/api/products?' + qs({ q: prodSearch.value.trim(), sort: 'name', page, page_size: 50 }));
      pp.page = d.page; pp.pages = d.pages;
      const rows = d.items.map(productRow).join('');
      if (append === true) prodResults.insertAdjacentHTML('beforeend', rows);
      else prodResults.innerHTML = rows || '<div class="empty-state"><i class="bi bi-search"></i>No products found</div>';
      prodResults.querySelector('#loadMore')?.remove();
      if (d.page < d.pages) prodResults.insertAdjacentHTML('beforeend',
        '<button type="button" class="list-group-item list-group-item-action text-center text-primary fw-semibold" id="loadMore"><i class="bi bi-arrow-down-circle me-1"></i>Load more products</button>');
      const shown = prodResults.querySelectorAll('[data-add]').length;
      prodCount.textContent = d.total ? `Showing ${shown} of ${d.total} products` : '';
    } catch (e) { toastError(e); }
  }
  prodSearch.addEventListener('input', debounce(() => searchProducts(false)));
  prodResults.addEventListener('click', e => {
    if (e.target.closest('#loadMore')) { searchProducts(true); return; }
    const b = e.target.closest('[data-add]'); if (!b) return;
    const p = JSON.parse(b.dataset.add);
    const line = cart.get(p.id);
    if (line) { if (line.qty < line.stock) line.qty++; else toast('No more stock available', 'warning'); }
    else cart.set(p.id, { ...p, qty: 1, disc: 0 });
    renderCart();
  });

  /* ---------- cart ---------- */
  const lineTotal = l => Math.round(l.price * l.qty * (100 - l.disc)) / 100;
  function renderCart() {
    if (!cart.size) { cartBody.innerHTML = emptyRow(5, 'Cart is empty. Pick products on the left.', 'cart'); cartTotal.textContent = fmtMoney(0); return; }
    let total = 0;
    cartBody.innerHTML = [...cart.values()].map(l => {
      total += lineTotal(l);
      return `<tr><td><div class="fw-semibold">${esc(l.name)}</div><small class="text-muted">${fmtMoney(l.price)} &middot; max ${l.stock}</small></td>
        <td><input type="number" class="form-control form-control-sm" min="1" max="${l.stock}" value="${l.qty}" data-qty="${l.id}"></td>
        <td><input type="number" class="form-control form-control-sm" min="0" max="100" step="0.5" value="${l.disc}" data-disc="${l.id}"></td>
        <td class="text-end fw-semibold">${fmtMoney(lineTotal(l))}</td>
        <td class="text-end"><button class="btn btn-sm btn-link text-danger" data-rm="${l.id}"><i class="bi bi-x-lg"></i></button></td></tr>`;
    }).join('');
    cartTotal.textContent = fmtMoney(total);
  }
  cartBody.addEventListener('change', e => {
    const q = e.target.dataset.qty, d = e.target.dataset.disc;
    if (q) { const l = cart.get(Number(q)); let v = parseInt(e.target.value, 10); if (!(v >= 1)) v = 1; if (v > l.stock) { v = l.stock; toast('Limited to available stock', 'warning'); } l.qty = v; }
    if (d) { const l = cart.get(Number(d)); let v = parseFloat(e.target.value); if (!(v >= 0)) v = 0; if (v > 100) v = 100; l.disc = v; }
    renderCart();
  });
  cartBody.addEventListener('click', e => { const r = e.target.closest('[data-rm]'); if (r) { cart.delete(Number(r.dataset.rm)); renderCart(); } });
  clearCart.addEventListener('click', () => { cart.clear(); renderCart(); });

  completeSale.addEventListener('click', async () => {
    if (!cart.size) { toast('Add at least one product', 'warning'); return; }
    const items = [...cart.values()].map(l => ({ product_id: l.id, quantity: l.qty, discount: l.disc }));
    try {
      await withButton(completeSale, async () => {
        const sale = await api.post('/api/sales', { items, customer_id: customer ? customer.customer_id : null });
        toast(`Sale #${sale.sale_id} completed - ${fmtMoney(sale.total_amount)}`);
        cart.clear(); renderCart(); searchProducts(false); loadHistory(); setCustomer(null); showSale(sale);
      });
    } catch (err) { toastError(err); searchProducts(false); }
  });

  /* ---------- history ---------- */
  function showSale(s) {
    saleTitle.textContent = `Sale #${s.sale_id}`;
    saleBody.innerHTML = `<div class="d-flex justify-content-between mb-3"><div><div class="text-muted small">Date</div>${fmtDateTime(s.sale_date)}</div>
      <div><div class="text-muted small">Employee</div>${esc(s.employee_name)}</div><div><div class="text-muted small">Customer</div>${esc(s.customer_name || 'Walk-in')}</div><div class="text-end"><div class="text-muted small">Total</div><span class="fs-5 fw-bold">${fmtMoney(s.total_amount)}</span></div></div>
      <table class="table table-sm"><thead><tr><th>Product</th><th class="text-end">Qty</th><th class="text-end">Price</th><th class="text-end">Disc</th><th class="text-end">Subtotal</th></tr></thead><tbody>
      ${s.items.map(i => `<tr><td>${esc(i.product_name)} <small class="text-muted">${esc(i.sku)}</small></td><td class="text-end">${i.quantity}</td><td class="text-end">${fmtMoney(i.unit_price)}</td><td class="text-end">${i.discount}%</td><td class="text-end">${fmtMoney(i.subtotal)}</td></tr>`).join('')}</tbody></table>`;
    invoiceLink.href = `/api/sales/${s.sale_id}/invoice`;
    returnLink.href = `/returns?sale=${s.sale_id}`;
    getModal('saleModal').show();
  }
  async function loadHistory() {
    histBody.innerHTML = spinnerRow(7);
    try {
      const d = await api.get('/api/sales?' + qs({ start: hFrom.value, end: hTo.value, page: st.page, page_size: 10 }));
      histBody.innerHTML = d.items.length ? d.items.map(s => `<tr><td>#${s.sale_id}</td><td>${fmtDateTime(s.sale_date)}</td><td>${esc(s.employee_name)}</td><td>${esc(s.customer_name || 'Walk-in')}</td>
        <td class="text-end">${s.item_count}</td><td class="text-end fw-semibold">${fmtMoney(s.total_amount)}</td>
        <td class="text-end"><button class="btn btn-sm btn-outline-primary" data-view="${s.sale_id}"><i class="bi bi-eye"></i></button></td></tr>`).join('') : emptyRow(7, 'No sales found', 'receipt');
      renderPagination('histPager', d.page, d.pages, d.total, p => { st.page = p; loadHistory(); });
    } catch (e) { histBody.innerHTML = emptyRow(7, e.message); }
  }
  histBody.addEventListener('click', async e => {
    const b = e.target.closest('[data-view]'); if (!b) return;
    try { showSale(await api.get('/api/sales/' + b.dataset.view)); } catch (err) { toastError(err); }
  });
  hFilter.addEventListener('click', () => { st.page = 1; loadHistory(); });

  /* ---------- CSV import (admin) ---------- */
  if (document.getElementById('csvBtn')) {
    csvBtn.addEventListener('click', async () => {
      const file = csvFile.files[0];
      if (!file) { toast('Choose a CSV file first', 'warning'); return; }
      const fd = new FormData(); fd.append('file', file);
      try {
        await withButton(csvBtn, async () => {
          const res = await fetch('/api/sales/import', { method: 'POST', body: fd, credentials: 'same-origin' });
          const data = await res.json();
          if (!res.ok) throw new Error(extractError(data, res.status));
          csvResult.innerHTML = `<div class="alert alert-success mb-2">Imported <strong>${data.imported}</strong> rows, skipped <strong>${data.skipped}</strong>.</div>` +
            (data.errors.length ? `<ul class="small text-danger">${data.errors.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : '');
          loadHistory();
        });
      } catch (err) { toastError(err); }
    });
  }

  /* ---------- customer picker ---------- */
  function setCustomer(c) {
    customer = c;
    custInput.value = c ? c.full_name + (c.phone ? ' (' + c.phone + ')' : '') : '';
    custInput.readOnly = !!c; custList.classList.add('d-none');
  }
  async function findCustomers() {
    const q = custInput.value.trim();
    if (customer || q.length < 1) { custList.classList.add('d-none'); return; }
    try {
      const d = await api.get('/api/customers?' + qs({ q, page_size: 6 }));
      custList.innerHTML = d.items.length ? d.items.map(c => `<button type="button" class="list-group-item list-group-item-action" data-c='${esc(JSON.stringify(c))}'>
        <div class="fw-semibold">${esc(c.full_name)}</div><small class="text-muted">${esc(c.phone || 'no phone')}</small></button>`).join('')
        : '<div class="list-group-item text-muted small">No match. Use the + button to add a customer.</div>';
      custList.classList.remove('d-none');
    } catch (e) { toastError(e); }
  }
  custInput.addEventListener('input', debounce(findCustomers, 250));
  custList.addEventListener('click', e => { const b = e.target.closest('[data-c]'); if (b) setCustomer(JSON.parse(b.dataset.c)); });
  custClear.addEventListener('click', () => { setCustomer(null); custInput.focus(); });
  custNew.addEventListener('click', () => { newCustForm.reset(); newCustForm.classList.remove('was-validated'); getModal('newCustModal').show(); });
  newCustForm.addEventListener('submit', async e => {
    e.preventDefault(); newCustForm.classList.add('was-validated');
    if (!newCustForm.checkValidity()) return;
    try {
      const c = await api.post('/api/customers', { full_name: ncName.value.trim(), phone: ncPhone.value.trim() || null });
      getModal('newCustModal').hide(); setCustomer(c); toast('Customer added');
    } catch (err) { toastError(err); }
  });

  renderCart(); searchProducts(false); loadHistory();
})();
