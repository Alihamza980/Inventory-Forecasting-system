(function () {
  let sale = null, hist = { page: 1 };

  async function loadSaleData(id) {
    try {
      sale = await api.get('/api/returns/eligible/' + id);
      saleCard.classList.remove('d-none');
      saleHead.innerHTML = [['Sale', '#' + sale.sale_id], ['Date', fmtDateTime(sale.sale_date)], ['Customer', esc(sale.customer_name || 'Walk-in')],
        ['Served by', esc(sale.employee_name)], ['Sale total', fmtMoney(sale.total_amount)]]
        .map(([l, v]) => `<div><div class="text-muted small">${l}</div><div class="fw-semibold">${v}</div></div>`).join('');
      windowWarn.classList.toggle('d-none', sale.window_ok);
      windowWarn.textContent = `The ${sale.window_days}-day return window has passed. Only a manager or admin can process this return.`;
      retBody.innerHTML = sale.items.map(i => `<tr data-id="${i.sale_item_id}" data-unit="${i.unit_net}">
        <td class="fw-semibold">${esc(i.product_name)}<br><small class="text-muted">${esc(i.sku)}</small></td>
        <td class="text-end">${i.sold}</td><td class="text-end">${i.returned}</td>
        <td class="text-end fw-semibold">${i.returnable}</td>
        <td><input type="number" class="form-control form-control-sm r-qty" min="0" max="${i.returnable}" value="0" ${i.returnable ? '' : 'disabled'}></td>
        <td class="text-center"><input type="checkbox" class="form-check-input r-restock" checked ${i.returnable ? '' : 'disabled'}></td>
        <td class="text-end r-refund">-</td></tr>`).join('');
      calc();
    } catch (e) { saleCard.classList.add('d-none'); toastError(e); }
  }

  function calc() {
    let total = 0;
    retBody.querySelectorAll('tr').forEach(tr => {
      const max = Number(tr.querySelector('.r-qty').max), q = Math.min(max, Math.max(0, parseInt(tr.querySelector('.r-qty').value, 10) || 0));
      const val = q * Number(tr.dataset.unit);
      tr.querySelector('.r-refund').textContent = q ? fmtMoney(val) : '-';
      total += val;
    });
    refundTotal.textContent = total ? fmtMoney(total) : '-';
  }
  retBody.addEventListener('input', calc);

  loadSale.addEventListener('click', () => { const v = parseInt(saleNo.value, 10); if (v > 0) loadSaleData(v); else toast('Enter a sale number', 'warning'); });
  saleNo.addEventListener('keydown', e => { if (e.key === 'Enter') loadSale.click(); });

  doReturn.addEventListener('click', async () => {
    const items = [];
    retBody.querySelectorAll('tr').forEach(tr => {
      const q = parseInt(tr.querySelector('.r-qty').value, 10) || 0;
      if (q > 0) items.push({ sale_item_id: Number(tr.dataset.id), quantity: q, restock: tr.querySelector('.r-restock').checked });
    });
    if (!items.length) { toast('Enter a quantity for at least one item', 'warning'); return; }
    if (retReason.value.trim().length < 3) { toast('Please enter a reason', 'warning'); retReason.focus(); return; }
    if (!await confirmBox('Process this return and refund the customer?', 'Process return')) return;
    try {
      await withButton(doReturn, async () => {
        const r = await api.post('/api/returns', { sale_id: sale.sale_id, reason: retReason.value.trim(), items });
        toast(`Return #${r.return_id} saved. Refund: ${fmtMoney(r.total_refund)}`);
        retReason.value = ''; await loadSaleData(sale.sale_id); loadHist();
      });
    } catch (e) { toastError(e); }
  });

  async function loadHist() {
    histBody.innerHTML = spinnerRow(8);
    try {
      const d = await api.get('/api/returns?' + qs({ page: hist.page, page_size: 10 }));
      histBody.innerHTML = d.items.length ? d.items.map(r => `<tr><td>#${r.return_id}</td><td>${fmtDateTime(r.return_date)}</td><td>#${r.sale_id}</td>
        <td>${esc(r.customer_name || 'Walk-in')}</td><td>${esc(r.reason)}</td><td>${esc(r.employee_name)}</td>
        <td class="text-end fw-semibold text-danger">-${fmtMoney(r.total_refund)}</td>
        <td class="text-end"><button class="btn btn-sm btn-outline-secondary" data-view='${esc(JSON.stringify(r))}'><i class="bi bi-eye"></i></button></td></tr>`).join('')
        : emptyRow(8, 'No returns yet', 'arrow-return-left');
      renderPagination('histPager', d.page, d.pages, d.total, p => { hist.page = p; loadHist(); });
    } catch (e) { histBody.innerHTML = emptyRow(8, e.message); }
  }
  histBody.addEventListener('click', e => {
    const b = e.target.closest('[data-view]'); if (!b) return;
    const r = JSON.parse(b.dataset.view);
    retTitle.textContent = `Return #${r.return_id} (sale #${r.sale_id})`;
    retBodyModal.innerHTML = `<p class="text-muted">${esc(r.reason)}</p><table class="table table-sm"><thead><tr><th>Product</th><th class="text-end">Qty</th><th>Stock</th><th class="text-end">Refund</th></tr></thead><tbody>
      ${r.items.map(i => `<tr><td>${esc(i.product_name)}</td><td class="text-end">${i.quantity}</td><td>${i.restocked ? '<span class="badge text-bg-success">Restocked</span>' : '<span class="badge text-bg-danger">Damaged</span>'}</td><td class="text-end">${fmtMoney(i.refund_amount)}</td></tr>`).join('')}</tbody></table>
      <div class="text-end fw-bold">Total refund: ${fmtMoney(r.total_refund)}</div>`;
    getModal('retModal').show();
  });

  const preset = new URLSearchParams(location.search).get('sale');
  if (preset) { saleNo.value = preset; loadSaleData(preset); }
  loadHist();
})();
