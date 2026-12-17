(function () {
  let editingId = null, cache = [];
  const tbody = document.getElementById('tbody');

  async function load() {
    tbody.innerHTML = spinnerRow(4);
    try {
      cache = await api.get('/api/categories');
      tbody.innerHTML = cache.length ? cache.map(c => `<tr><td class="fw-semibold">${esc(c.category_name)}</td><td>${esc(c.description || '-')}</td>
        <td class="text-end"><span class="badge text-bg-light">${c.product_count}</span></td>
        <td class="text-end"><button class="btn btn-sm btn-outline-primary" data-edit="${c.category_id}"><i class="bi bi-pencil"></i></button>
        ${IS_ADMIN ? ` <button class="btn btn-sm btn-outline-danger" data-del="${c.category_id}" data-name="${esc(c.category_name)}"><i class="bi bi-trash"></i></button>` : ''}</td></tr>`).join('')
        : emptyRow(4, 'No categories yet', 'tags');
    } catch (e) { tbody.innerHTML = emptyRow(4, e.message); }
  }

  function openForm(c) {
    editingId = c ? c.category_id : null;
    modalTitle.textContent = c ? 'Edit category' : 'Add category';
    cName.value = c?.category_name || ''; cDesc.value = c?.description || '';
    catForm.classList.remove('was-validated');
    getModal('catModal').show();
  }
  addBtn.addEventListener('click', () => openForm());

  catForm.addEventListener('submit', async e => {
    e.preventDefault(); catForm.classList.add('was-validated');
    if (!catForm.checkValidity()) return;
    const body = { category_name: cName.value.trim(), description: cDesc.value.trim() || null };
    try {
      if (editingId) await api.put('/api/categories/' + editingId, body); else await api.post('/api/categories', body);
      getModal('catModal').hide(); toast('Category saved'); load();
    } catch (err) { toastError(err); }
  });

  tbody.addEventListener('click', async e => {
    const edit = e.target.closest('[data-edit]'), del = e.target.closest('[data-del]');
    if (edit) openForm(cache.find(c => c.category_id == edit.dataset.edit));
    if (del) {
      if (!await confirmBox(`Delete category "${del.dataset.name}"?`, 'Delete')) return;
      try { await api.del('/api/categories/' + del.dataset.del); toast('Category deleted'); load(); } catch (err) { toastError(err); }
    }
  });
  load();
})();
