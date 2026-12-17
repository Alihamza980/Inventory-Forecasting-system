(async function () {
  let d;
  try { d = await api.get('/api/dashboard/summary'); } catch (e) { toastError(e); return; }
  const set = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = v; };

  set('stProducts', fmtNum(d.total_products));
  set('stRevenue30', fmtMoney(d.revenue_30d));
  set('stSales', fmtNum(d.total_sales));
  set('stRevenue', fmtMoney(d.total_revenue));
  set('stValue', d.inventory_value == null ? '-' : fmtMoney(d.inventory_value));
  set('stProfit', d.profit_30d == null ? '-' : fmtMoney(d.profit_30d));
  set('stLow', fmtNum(d.low_stock_count));
  set('stOut', fmtNum(d.out_of_stock_count));

  drawChart('chRevenue', {
    type: 'line',
    data: { labels: d.revenue_trend.map(r => fmtDay(r.date)),
      datasets: [{ label: 'Revenue', data: d.revenue_trend.map(r => r.revenue), borderColor: '#4f46e5',
        backgroundColor: 'rgba(79,70,229,.12)', fill: true, tension: .35, pointRadius: 0 }] },
    options: { plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true } } }
  });

  drawChart('chTop', {
    type: 'bar',
    data: { labels: d.top_products.map(p => p.name), datasets: [{ label: 'Units', data: d.top_products.map(p => p.units), backgroundColor: PALETTE }] },
    options: { indexAxis: 'y', plugins: { legend: { display: false } } }
  });

  drawChart('chCategory', {
    type: 'doughnut',
    data: { labels: d.sales_by_category.map(c => c.category), datasets: [{ data: d.sales_by_category.map(c => c.revenue), backgroundColor: PALETTE }] },
    options: { plugins: { legend: { position: 'right' } }, cutout: '62%' }
  });

  if (d.forecast_chart) {
    const h = d.forecast_chart.history, f = d.forecast_chart.forecast;
    if (!f.length) {
      document.getElementById('chForecast').parentElement.classList.add('d-none');
      document.getElementById('fcEmpty').classList.remove('d-none');
    } else {
      const labels = [...h.map(x => x.date), ...f.map(x => x.date)];
      drawChart('chForecast', {
        type: 'line',
        data: { labels: labels.map(fmtDay), datasets: [
          { label: 'Actual', data: [...h.map(x => x.quantity), ...f.map(() => null)], borderColor: '#06b6d4', tension: .3, pointRadius: 0 },
          { label: 'AI forecast', data: [...h.map(() => null), ...f.map(x => x.quantity)], borderColor: '#4f46e5', borderDash: [6, 4], tension: .3, pointRadius: 0 }] },
        options: { scales: { y: { beginAtZero: true } } }
      });
    }
  }

  document.getElementById('recentSales').innerHTML = d.recent_sales.length
    ? d.recent_sales.map(s => `<tr><td>#${s.sale_id}</td><td>${fmtDateTime(s.date)}</td><td>${esc(s.employee)}</td><td class="text-end fw-semibold">${fmtMoney(s.total)}</td></tr>`).join('')
    : emptyRow(4, 'No sales yet', 'receipt');

  const tx = document.getElementById('recentTx');
  if (tx) tx.innerHTML = d.recent_transactions.length
    ? d.recent_transactions.map(t => `<tr><td>${esc(t.product)}</td><td>${badge(t.type)}</td>
        <td class="text-end ${t.quantity < 0 ? 'text-danger' : 'text-success'}">${t.quantity > 0 ? '+' : ''}${t.quantity}</td><td>${fmtDateTime(t.date)}</td></tr>`).join('')
    : emptyRow(4, 'No transactions yet');
})();
