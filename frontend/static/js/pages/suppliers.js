(function () {
  let editingId = null, cache = [];
  const tbody = document.getElementById('tbody');

  async function load() {
    tbody.innerHTML = spinnerRow(6);
    try {
      cache = await api.get('/api/suppliers');
      tbody.innerHTML = cache.length ? cache.map(s => `<tr><td class="fw-semibold">${esc(s.supplier_name)}</td><td>${esc(s.email || '-')}</td>
        <td>${esc(s.phone || '-')}</td><td>${esc(s.address || '-')}</td><td class="text-end">${s.lead_time_days} days</td>
        <td class="text-end"><button class="btn btn-sm btn-outline-primary" data-edit="${s.supplier_id}"><i class="bi bi-pencil"></i></button>
        ${IS_ADMIN ? ` <button class="btn btn-sm btn-outline-danger" data-del="${s.supplier_id}" data-name="${esc(s.supplier_name)}"><i class="bi bi-trash"></i></button>` : ''}</td></tr>`).join('')
        : emptyRow(6, 'No suppliers yet', 'truck');
    } catch (e) { tbody.innerHTML = emptyRow(6, e.message); }
  }

  function openForm(s) {
    editingId = s ? s.supplier_id : null;
    modalTitle.textContent = s ? 'Edit supplier' : 'Add supplier';
    sName.value = s?.supplier_name || ''; sEmail.value = s?.email || ''; sPhone.value = s?.phone || '';
    sAddress.value = s?.address || ''; sLead.value = s?.lead_time_days ?? 7;
    supForm.classList.remove('was-validated');
    getModal('supModal').show();
  }
  addBtn.addEventListener('click', () => openForm());

  supForm.addEventListener('submit', async e => {
    e.preventDefault(); supForm.classList.add('was-validated');
    if (!supForm.checkValidity()) return;
    const body = { supplier_name: sName.value.trim(), email: sEmail.value.trim() || null, phone: sPhone.value.trim() || null,
      address: sAddress.value.trim() || null, lead_time_days: Number(sLead.value) };
    try {
      if (editingId) await api.put('/api/suppliers/' + editingId, body); else await api.post('/api/suppliers', body);
      getModal('supModal').hide(); toast('Supplier saved'); load();
    } catch (err) { toastError(err); }
  });

  tbody.addEventListener('click', async e => {
    const edit = e.target.closest('[data-edit]'), del = e.target.closest('[data-del]');
    if (edit) openForm(cache.find(s => s.supplier_id == edit.dataset.edit));
    if (del) {
      if (!await confirmBox(`Delete supplier "${del.dataset.name}"?`, 'Delete')) return;
      try { await api.del('/api/suppliers/' + del.dataset.del); toast('Supplier deleted'); load(); } catch (err) { toastError(err); }
    }
  });
  load();
})();
