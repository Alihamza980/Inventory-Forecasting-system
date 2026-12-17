(function () {
  const state = { page: 1, editingId: null, imageUrl: null };
  const BLANK = 'data:image/gif;base64,R0lGODlhAQABAAAAACH5BAEKAAEALAAAAAABAAEAAAICTAEAOw==';
  const tbody = document.getElementById('tbody');
  const f = { q: fSearch, category: fCategory, status: fStatus, sort: fSort, size: fSize };

  // preselect filter from URL (?status=low_stock) used by dashboard links
  const urlStatus = new URLSearchParams(location.search).get('status');
  if (urlStatus) f.status.value = urlStatus;

  if (IS_STAFF) {
    document.getElementById('addWrap').innerHTML = '<button class="btn btn-primary" id="addBtn"><i class="bi bi-plus-lg me-1"></i>Add product</button>';
    document.getElementById('addBtn').addEventListener('click', () => openForm());
  }

  async function loadLookups() {
    const cats = await api.get('/api/categories');
    const opts = cats.map(c => `<option value="${c.category_id}">${esc(c.category_name)}</option>`).join('');
    fCategory.insertAdjacentHTML('beforeend', opts);
    pCategory.insertAdjacentHTML('beforeend', opts);
    if (IS_STAFF) {
      const sups = await api.get('/api/suppliers');
      pSupplier.insertAdjacentHTML('beforeend', sups.map(s => `<option value="${s.supplier_id}">${esc(s.supplier_name)}</option>`).join(''));
    }
  }

  async function load() {
    tbody.innerHTML = spinnerRow(10);
    try {
      const data = await api.get('/api/products?' + qs({ q: f.q.value.trim(), category_id: f.category.value,
        status: f.status.value, sort: f.sort.value, page: state.page, page_size: Number(f.size.value) }));
      tbody.innerHTML = data.items.length ? data.items.map(row).join('') : emptyRow(10, 'No products match your filters', 'box');
      renderPagination('pager', data.page, data.pages, data.total, p => { state.page = p; load(); });
    } catch (e) { tbody.innerHTML = emptyRow(10, e.message, 'exclamation-triangle'); }
  }

  function row(p) {
    const actions = IS_STAFF
      ? `<button class="btn btn-sm btn-outline-primary" data-edit="${p.product_id}" title="Edit"><i class="bi bi-pencil"></i></button>` +
        (IS_ADMIN ? ` <button class="btn btn-sm btn-outline-danger" data-del="${p.product_id}" data-name="${esc(p.product_name)}" title="Delete"><i class="bi bi-trash"></i></button>` : '')
      : '<span class="text-muted">-</span>';
    return `<tr><td>${thumb(p.image_url)}</td><td><code>${esc(p.sku)}</code></td><td class="fw-semibold">${esc(p.product_name)}</td>
      <td>${esc(p.category_name || '-')}</td><td>${esc(p.supplier_name || '-')}</td>
      <td class="text-end">${fmtMoney(p.purchase_price)}</td><td class="text-end">${fmtMoney(p.selling_price)}</td>
      <td class="text-end fw-semibold">${fmtNum(p.current_stock)}</td><td>${badge(p.stock_status)}</td><td class="text-end">${actions}</td></tr>`;
  }

  function openForm(p) {
    state.editingId = p ? p.product_id : null;
    document.getElementById('modalTitle').textContent = p ? 'Edit product' : 'Add product';
    pName.value = p?.product_name || ''; pSku.value = p?.sku || '';
    pCategory.value = p?.category_id ?? ''; pSupplier.value = p?.supplier_id ?? '';
    pCost.value = p?.purchase_price ?? ''; pPrice.value = p?.selling_price ?? ''; pMin.value = p?.minimum_stock ?? 10;
    pStock.value = 0;
    pImage.value = ''; state.imageUrl = p?.image_url || null;
    imgPreview.src = state.imageUrl || BLANK; imgRemove.classList.toggle('d-none', !state.imageUrl);
    openingWrap.classList.toggle('d-none', !!p);
    stockNote.classList.toggle('d-none', !p);
    productForm.classList.remove('was-validated');
    getModal('productModal').show();
  }

  productForm.addEventListener('submit', async e => {
    e.preventDefault();
    productForm.classList.add('was-validated');
    if (!productForm.checkValidity()) return;
    const body = {
      product_name: pName.value.trim(), sku: pSku.value.trim(),
      category_id: pCategory.value ? Number(pCategory.value) : null,
      supplier_id: pSupplier.value ? Number(pSupplier.value) : null,
      purchase_price: Number(pCost.value), selling_price: Number(pPrice.value),
      minimum_stock: Number(pMin.value)
    };
    const file = pImage.files[0];
    if (file && file.size > 2 * 1024 * 1024) { toast('Picture is larger than 2 MB', 'warning'); return; }
    try {
      let saved;
      if (state.editingId) saved = await api.put('/api/products/' + state.editingId, body);
      else saved = await api.post('/api/products', { ...body, current_stock: Number(pStock.value || 0) });
      if (file) {
        const fd = new FormData(); fd.append('file', file);
        const res = await fetch(`/api/products/${saved.product_id}/image`, { method: 'POST', body: fd, credentials: 'same-origin' });
        if (!res.ok) toast('Product saved, but the picture was rejected: ' + extractError(await res.json().catch(() => null), res.status), 'warning');
      }
      getModal('productModal').hide();
      toast(state.editingId ? 'Product updated' : 'Product created');
      load();
    } catch (err) { toastError(err); }
  });

  pImage.addEventListener('change', () => {
    const f = pImage.files[0];
    if (f) { imgPreview.src = URL.createObjectURL(f); imgRemove.classList.add('d-none'); }
  });
  imgRemove.addEventListener('click', async () => {
    if (!state.editingId || !await confirmBox('Remove this picture?', 'Remove')) return;
    try { await api.del(`/api/products/${state.editingId}/image`); state.imageUrl = null; imgPreview.src = BLANK; imgRemove.classList.add('d-none'); toast('Picture removed'); load(); }
    catch (err) { toastError(err); }
  });

  tbody.addEventListener('click', async e => {
    const edit = e.target.closest('[data-edit]'), del = e.target.closest('[data-del]');
    if (edit) {
      try { openForm(await api.get('/api/products/' + edit.dataset.edit)); } catch (err) { toastError(err); }
    } else if (del) {
      if (!await confirmBox(`Delete "${del.dataset.name}"? Sales history is kept.`, 'Delete')) return;
      try { await api.del('/api/products/' + del.dataset.del); toast('Product deleted'); load(); } catch (err) { toastError(err); }
    }
  });

  f.q.addEventListener('input', debounce(() => { state.page = 1; load(); }));
  [f.category, f.status, f.sort, f.size].forEach(el => el.addEventListener('change', () => { state.page = 1; load(); }));
  loadLookups().then(load).catch(toastError);
})();
