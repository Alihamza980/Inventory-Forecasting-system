(function () {
  let days = 30;
  async function load() {
    try {
      const d = await api.get('/api/analytics/profit?days=' + days);
      const s = d.summary;
      kRev.textContent = fmtMoney(s.revenue); kCost.textContent = fmtMoney(s.cost); kProfit.textContent = fmtMoney(s.profit);
      kMargin.textContent = fmtNum(s.margin, 1) + '%'; kRefund.textContent = fmtMoney(s.refunds);
      const step = days > 90 ? 7 : 1;                 // keep long periods readable (weekly points)
      const t = d.trend.filter((_, i) => i % step === 0);
      drawChart('chTrend', { type: 'line',
        data: { labels: t.map(x => fmtDay(x.date)), datasets: [
          { label: 'Revenue', data: t.map(x => x.revenue), borderColor: '#4f46e5', backgroundColor: 'rgba(79,70,229,.10)', fill: true, tension: .3, pointRadius: 0 },
          { label: 'Profit', data: t.map(x => x.profit), borderColor: '#10b981', tension: .3, pointRadius: 0 }] },
        options: { interaction: { mode: 'index', intersect: false }, scales: { y: { beginAtZero: true } } } });
      drawChart('chCat', { type: 'bar',
        data: { labels: d.categories.map(c => c.category), datasets: [{ label: 'Profit', data: d.categories.map(c => c.profit), backgroundColor: PALETTE }] },
        options: { indexAxis: 'y', plugins: { legend: { display: false } } } });
      topBody.innerHTML = d.top_products.length ? d.top_products.map(p => `<tr><td><div class="fw-semibold">${esc(p.product_name)}</div><small class="text-muted">${esc(p.category)}</small></td>
        <td class="text-end">${fmtNum(p.units)}</td><td class="text-end">${fmtMoney(p.revenue)}</td><td class="text-end fw-semibold">${fmtMoney(p.profit)}</td><td class="text-end">${marginBadge(p.margin)}</td></tr>`).join('') : emptyRow(5, 'No sales in this period');
      lowBody.innerHTML = d.low_margin.length ? d.low_margin.map(p => `<tr><td>${esc(p.product_name)}</td><td class="text-end">${fmtMoney(p.profit)}</td><td class="text-end">${marginBadge(p.margin)}</td></tr>`).join('') : emptyRow(3, 'No data');
    } catch (e) { toastError(e); }
  }
  period.addEventListener('click', e => {
    const b = e.target.closest('[data-d]'); if (!b) return;
    period.querySelectorAll('button').forEach(x => x.classList.remove('active')); b.classList.add('active');
    days = Number(b.dataset.d); load();
  });
  load();
})();
