(function () {
  const st = { horizon: 30, productId: null, recs: [], summary: [], loadedRec: false, loadedSeg: false };

  const SEG_COLORS = { 'High demand': 'success', 'Medium demand': 'primary', 'Slow-moving': 'warning' };
  const noForecast = msg => { noForecastText.textContent = msg; document.getElementById('noForecast').classList.remove('d-none'); };

  /* ---------- model status ---------- */
  async function loadModel() {
    try {
      const m = await api.get('/api/forecast/model');
      if (!m.trained) {
        mName.textContent = 'No model trained'; mMeta.textContent = 'Click "Train model" to learn from your sales history.'; mMetrics.innerHTML = '';
        genBtn.disabled = true;
      } else {
        genBtn.disabled = false;
        mName.textContent = m.model_name;
        mMeta.textContent = `Trained ${fmtDateTime(m.trained_at)} on data up to ${fmtDay(m.train_end_date)}` +
          (m.forecasts_generated ? ` · forecasts generated ${fmtDateTime(m.forecasts_created_at)}` : ' · forecasts not generated yet');
        const mt = m.metrics;
        mMetrics.innerHTML = [['MAE', fmtNum(mt.mae, 2)], ['RMSE', fmtNum(mt.rmse, 2)], ['MAPE', mt.mape == null ? '-' : fmtNum(mt.mape, 1) + '%']]
          .map(([l, v]) => `<div><div class="text-muted small">${l}</div><div class="fw-bold fs-5">${v}</div></div>`).join('');
      }
      renderRuns(m);
      return m;
    } catch (e) { toastError(e); }
  }

  function renderRuns(m) {
    runsBody.innerHTML = m.runs.length ? m.runs.map(r => `<tr class="${r.is_selected ? 'table-success' : ''}"><td class="fw-semibold">${esc(r.model_name)}</td>
      <td class="text-end">${fmtNum(r.mae, 3)}</td><td class="text-end">${fmtNum(r.rmse, 3)}</td><td class="text-end">${r.mape == null ? '-' : fmtNum(r.mape, 1)}</td>
      <td>${r.is_selected ? '<span class="badge text-bg-success">Selected</span>' : ''}</td></tr>`).join('') : emptyRow(5, 'Train the model to see results', 'clipboard-data');
    if (m.runs.length) drawChart('chRuns', { type: 'bar',
      data: { labels: m.runs.map(r => r.model_name), datasets: [
        { label: 'MAE', data: m.runs.map(r => r.mae), backgroundColor: '#06b6d4' },
        { label: 'RMSE', data: m.runs.map(r => r.rmse), backgroundColor: '#4f46e5' }] } });
    if (m.feature_importance.length) drawChart('chImp', { type: 'bar',
      data: { labels: m.feature_importance.map(f => f.feature), datasets: [{ label: 'Importance', data: m.feature_importance.map(f => f.importance), backgroundColor: '#4f46e5' }] },
      options: { indexAxis: 'y', plugins: { legend: { display: false } } } });
  }

  trainBtn.addEventListener('click', async () => {
    if (!await confirmBox('Train models on all sales history now? This can take up to a minute.', 'Train')) return;
    try {
      genBtn.disabled = true;                       // never run both jobs at once
      await withButton(trainBtn, async () => {
        const r = await api.post('/api/forecast/train');
        toast(`Training complete - best model: ${r.best_model}`);
        await loadModel();
        document.getElementById('noForecast').classList.remove('d-none');
        noForecast('Model trained. Click "Generate forecasts" to create predictions with the new model.');
        st.loadedRec = false; st.loadedSeg = false;
      });
    } catch (e) { toastError(e); loadModel(); }
  });

  genBtn.addEventListener('click', async () => {
    try {
      trainBtn.disabled = true;
      await withButton(genBtn, async () => {
        const r = await api.post('/api/forecast/generate');
        toast(`Forecasts generated for ${r.products_forecasted} products (${r.days} days)`);
        document.getElementById('noForecast').classList.add('d-none');
        st.loadedRec = false;
        await Promise.all([loadModel(), loadSummary()]);
        if (st.productId) loadProductForecast();
        if (document.getElementById('tabRec').classList.contains('active')) loadRecs();
      });
    } catch (e) { toastError(e); } finally { trainBtn.disabled = false; }
  });

  /* ---------- forecast summary + product chart ---------- */
  async function loadSummary() {
    try {
      st.summary = await api.get('/api/forecast/summary');
      renderSummary();
      if (!st.productId && st.summary.length) { st.productId = st.summary[0].product_id; }
      fcProduct.innerHTML = st.summary.map(p => `<option value="${p.product_id}">${esc(p.product_name)}</option>`).join('');
      if (st.productId) { fcProduct.value = st.productId; loadProductForecast(); }
      document.getElementById('noForecast').classList.add('d-none');
    } catch (e) {
      sumBody.innerHTML = emptyRow(7, 'No forecasts yet', 'graph-up');
      noForecast(e.message);
    }
  }
  function renderSummary() {
    const q = sumSearch.value.trim().toLowerCase();
    const rows = st.summary.filter(r => !q || r.product_name.toLowerCase().includes(q) || r.sku.toLowerCase().includes(q));
    sumBody.innerHTML = rows.length ? rows.map(r => `<tr><td><code>${esc(r.sku)}</code></td><td class="fw-semibold">${esc(r.product_name)}</td><td>${esc(r.category_name || '-')}</td>
      <td class="text-end">${fmtNum(r.current_stock)}</td><td class="text-end">${fmtNum(r.next_7, 1)}</td><td class="text-end fw-semibold">${fmtNum(r.next_30, 1)}</td><td class="text-end">${fmtNum(r.next_90, 1)}</td></tr>`).join('')
      : emptyRow(7, 'No matching products');
  }
  sumSearch.addEventListener('input', debounce(renderSummary, 200));

  async function loadProductForecast() {
    try {
      const d = await api.get(`/api/forecast/product/${st.productId}?horizon=${st.horizon}`);
      const labels = [...d.history.map(x => x.date), ...d.forecast.map(x => x.date)];
      const hist = d.history.map(x => x.quantity), fc = d.forecast.map(x => x.quantity);
      const lastHist = hist.length ? hist[hist.length - 1] : null;
      drawChart('chProduct', { type: 'line',
        data: { labels: labels.map(fmtDay), datasets: [
          { label: 'Actual sales', data: [...hist, ...fc.map(() => null)], borderColor: '#06b6d4', backgroundColor: 'rgba(6,182,212,.1)', fill: true, tension: .25, pointRadius: 0 },
          { label: 'Forecast', data: [...hist.map((_, i) => i === hist.length - 1 ? lastHist : null), ...fc], borderColor: '#4f46e5', borderDash: [6, 4], tension: .25, pointRadius: 0 }] },
        options: { interaction: { mode: 'index', intersect: false }, scales: { y: { beginAtZero: true, title: { display: true, text: 'units / day' } } } } });
      kTotal.textContent = fmtNum(d.total_predicted, 0) + ' units';
      kAvg.textContent = fmtNum(d.avg_daily, 1);
      kStock.textContent = fmtNum(d.current_stock);
      kCover.textContent = d.avg_daily > 0 ? (() => { const n = Math.round(d.current_stock / d.avg_daily); return fmtNum(n) + (n === 1 ? ' day' : ' days'); })() : 'n/a';
    } catch (e) { toastError(e); }
  }
  fcProduct.addEventListener('change', () => { st.productId = Number(fcProduct.value); loadProductForecast(); });
  horizonBtns.addEventListener('click', e => {
    const b = e.target.closest('[data-h]'); if (!b) return;
    horizonBtns.querySelectorAll('button').forEach(x => x.classList.remove('active')); b.classList.add('active');
    st.horizon = Number(b.dataset.h); if (st.productId) loadProductForecast();
  });

  /* ---------- recommendations ---------- */
  async function loadRecs() {
    recBody.innerHTML = spinnerRow(11);
    try {
      st.recs = await api.get('/api/forecast/recommendations?planning_days=' + planDays.value);
      st.loadedRec = true; renderRecs();
    } catch (e) { recBody.innerHTML = emptyRow(11, e.message, 'info-circle'); }
  }
  function renderRecs() {
    const rs = st.recs;
    rUrgent.textContent = rs.filter(r => r.status === 'urgent' || r.status === 'out_of_stock').length;
    rReorder.textContent = rs.filter(r => r.suggested_order_qty > 0).length;
    rOver.textContent = rs.filter(r => r.status === 'overstock').length;
    rCost.textContent = fmtMoney(rs.reduce((a, r) => a + r.estimated_cost, 0));
    const f = recFilter.value;
    const rows = rs.filter(r => f === 'all' ? true : f === 'overstock' ? r.status === 'overstock' : r.status !== 'ok' && r.status !== 'overstock');
    recBody.innerHTML = rows.length ? rows.map(r => `<tr class="${r.status === 'out_of_stock' ? 'rec-out' : r.status === 'urgent' ? 'rec-urgent' : ''}">
      <td><div class="fw-semibold">${esc(r.product_name)}</div><small class="text-muted">${esc(r.sku)}</small></td><td>${esc(r.supplier_name || '-')}</td>
      <td class="text-end fw-semibold">${fmtNum(r.current_stock)}</td><td class="text-end">${fmtNum(r.on_order)}</td><td class="text-end">${r.lead_time_days} d</td>
      <td class="text-end">${fmtNum(r.reorder_point, 0)}</td><td class="text-end">${fmtNum(r.safety_stock, 0)}</td>
      <td>${badge(r.status, r.status === 'out_of_stock' ? 'Out of stock' : undefined)}</td>
      <td class="text-end fw-bold">${r.suggested_order_qty > 0 ? fmtNum(r.suggested_order_qty) : '-'}</td><td class="text-end">${r.suggested_order_qty > 0 ? fmtMoney(r.estimated_cost) : '-'}</td>
      <td class="text-end">${r.suggested_order_qty > 0 && r.supplier_id ? `<a class="btn btn-sm btn-outline-primary" href="/purchases?${qs({ supplier: r.supplier_id, product: r.product_id, qty: r.suggested_order_qty })}">Order</a>` : ''}</td></tr>`).join('')
      : emptyRow(11, f === 'action' ? 'Nothing needs reordering right now' : 'No products', 'check2-circle');
  }
  planDays.addEventListener('change', loadRecs);
  recFilter.addEventListener('change', renderRecs);
  document.querySelector('[data-bs-target="#tabRec"]').addEventListener('shown.bs.tab', () => { if (!st.loadedRec) loadRecs(); });

  /* ---------- segments ---------- */
  async function loadSegments() {
    segBody.innerHTML = spinnerRow(4);
    try {
      const rows = await api.get('/api/forecast/segments');
      segBody.innerHTML = rows.length ? rows.map(r => `<tr><td><div class="fw-semibold">${esc(r.product_name)}</div><small class="text-muted">${esc(r.sku)}</small></td>
        <td><span class="badge badge-status bg-${SEG_COLORS[r.segment] || 'secondary'}-subtle text-${SEG_COLORS[r.segment] || 'secondary'}-emphasis">${esc(r.segment)}</span></td>
        <td class="text-end">${fmtNum(r.avg_daily_demand, 2)}</td><td class="text-end">${fmtNum(r.demand_std, 2)}</td></tr>`).join('') : emptyRow(4, 'Not enough sales history');
      const counts = {}; rows.forEach(r => counts[r.segment] = (counts[r.segment] || 0) + 1);
      drawChart('chSeg', { type: 'doughnut', data: { labels: Object.keys(counts), datasets: [{ data: Object.values(counts), backgroundColor: ['#10b981', '#4f46e5', '#f59e0b'] }] }, options: { plugins: { legend: { position: 'bottom' } } } });
      st.loadedSeg = true;
    } catch (e) { segBody.innerHTML = emptyRow(4, e.message); }
  }
  document.querySelector('[data-bs-target="#tabSeg"]').addEventListener('shown.bs.tab', () => { if (!st.loadedSeg) loadSegments(); });

  /* ---------- init ---------- */
  (async function () {
    const m = await loadModel();
    if (m && m.trained && m.forecasts_generated) loadSummary();
    else if (m && m.trained) { sumBody.innerHTML = emptyRow(7, 'No forecasts yet', 'graph-up'); noForecast('Model is trained. Click "Generate forecasts" to create predictions.'); }
    else { sumBody.innerHTML = emptyRow(7, 'No model yet', 'cpu'); noForecast('No model yet. Click "Train model" to start.'); }
  })();
})();
