(function () {
  let editingId = null, cache = [];
  const tbody = document.getElementById('tbody');

  async function load() {
    tbody.innerHTML = spinnerRow(6);
    try {
      cache = await api.get('/api/users');
      tbody.innerHTML = cache.map(u => `<tr><td class="fw-semibold">${esc(u.full_name)}</td><td>${esc(u.email)}</td><td>${badge(u.role)}</td>
        <td>${u.is_active ? badge('received', 'Active') : badge('cancelled', 'Inactive')}</td><td>${fmtDateTime(u.created_at)}</td>
        <td class="text-end"><button class="btn btn-sm btn-outline-primary" data-edit="${u.user_id}"><i class="bi bi-pencil"></i></button></td></tr>`).join('');
    } catch (e) { tbody.innerHTML = emptyRow(6, e.message); }
  }

  function openForm(u) {
    editingId = u ? u.user_id : null;
    modalTitle.textContent = u ? 'Edit user' : 'Add user';
    uName.value = u?.full_name || ''; uEmail.value = u?.email || ''; uRole.value = u?.role || 'sales_employee';
    uPwd.value = ''; uPwd.required = !u; uPwdLabel.textContent = u ? 'New password (optional)' : 'Password *';
    activeWrap.classList.toggle('d-none', !u); uActive.checked = u ? u.is_active : true;
    userForm.classList.remove('was-validated');
    getModal('userModal').show();
  }
  addBtn.addEventListener('click', () => openForm());

  userForm.addEventListener('submit', async e => {
    e.preventDefault(); userForm.classList.add('was-validated');
    if (!userForm.checkValidity()) return;
    try {
      if (editingId) {
        const body = { full_name: uName.value.trim(), email: uEmail.value.trim(), role: uRole.value, is_active: uActive.checked };
        if (uPwd.value) body.password = uPwd.value;
        await api.put('/api/users/' + editingId, body);
      } else {
        await api.post('/api/users', { full_name: uName.value.trim(), email: uEmail.value.trim(), role: uRole.value, password: uPwd.value });
      }
      getModal('userModal').hide(); toast('User saved'); load();
    } catch (err) { toastError(err); }
  });

  tbody.addEventListener('click', e => {
    const edit = e.target.closest('[data-edit]');
    if (edit) openForm(cache.find(u => u.user_id == edit.dataset.edit));
  });
  load();
})();
