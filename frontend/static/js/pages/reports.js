(function () {
  rFrom.value = daysAgoISO(29); rTo.value = todayISO();
  const isSales = () => ['sales', 'profit', 'returns'].includes(rKind.value);   // reports that use a date range
  const toggleDates = () => [dateFromWrap, dateToWrap].forEach(w => w.classList.toggle('d-none', !isSales()));
  rKind.addEventListener('change', () => { toggleDates(); [dlCsv, dlPdf, dlXlsx].forEach(a => a.classList.add('disabled')); });
  toggleDates();

  const params = fmt => qs({ format: fmt, start: isSales() ? rFrom.value : '', end: isSales() ? rTo.value : '' });
  const isMoneyCol = c => /price|cost|value|subtotal|revenue|profit|refund/i.test(c) && !/%/.test(c);

  rPreview.addEventListener('click', async () => {
    try {
      await withButton(rPreview, async () => {
        const r = await api.get(`/api/reports/${rKind.value}?` + params('json'));
        rEmpty.classList.add('d-none'); rCard.classList.remove('d-none');
        rTitle.textContent = r.title;
        rNote.textContent = r.total_rows > r.rows.length ? `Showing first ${r.rows.length} of ${fmtNum(r.total_rows)} rows - download for the full report` : `${fmtNum(r.rows.length)} rows`;
        rSummary.innerHTML = '<div class="row g-3">' + Object.entries(r.summary).map(([k, v]) =>
          `<div class="col-auto"><div class="text-muted small">${esc(k)}</div><div class="fw-bold fs-5">${typeof v === 'number' ? (/revenue|value|cost|profit|refunded/i.test(k) && !/%/.test(k) ? fmtMoney(v) : fmtNum(v, 1)) : esc(v)}</div></div>`).join('') + '</div>';
        rHead.innerHTML = '<tr>' + r.columns.map(c => `<th>${esc(c)}</th>`).join('') + '</tr>';
        rBody.innerHTML = r.rows.length ? r.rows.map(row => '<tr>' + row.map((v, i) => {
          const col = r.columns[i];
          const txt = typeof v === 'number' ? (isMoneyCol(col) ? fmtMoney(v) : fmtNum(v, 1)) : esc(v);
          return `<td class="${typeof v === 'number' ? 'text-end' : ''}">${txt}</td>`;
        }).join('') + '</tr>').join('') : emptyRow(r.columns.length, 'No data for this selection');
        dlCsv.href = `/api/reports/${rKind.value}?` + params('csv'); dlPdf.href = `/api/reports/${rKind.value}?` + params('pdf');
        dlXlsx.href = `/api/reports/${rKind.value}?` + params('xlsx');
        [dlCsv, dlPdf, dlXlsx].forEach(a => a.classList.remove('disabled'));
      });
    } catch (e) { toastError(e); }
  });
})();
