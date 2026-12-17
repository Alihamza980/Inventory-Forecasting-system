(function () {
  const form = document.getElementById('loginForm');
  const errBox = document.getElementById('loginError');
  const btn = document.getElementById('loginBtn');

  document.getElementById('togglePwd').addEventListener('click', () => {
    const pw = document.getElementById('password');
    pw.type = pw.type === 'password' ? 'text' : 'password';
  });

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    errBox.classList.add('d-none');
    const email = document.getElementById('email').value.trim();
    const password = document.getElementById('password').value;
    if (!email || !password) { showError('Please enter your email and password.'); return; }
    btn.disabled = true; btn.textContent = 'Signing in...';
    try {
      const res = await fetch('/api/auth/login', {
        method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password })
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        const d = data.detail;
        showError(typeof d === 'string' ? d : 'Please enter a valid email address and password.');
        return;
      }
      window.location.href = '/dashboard';
    } catch (err) {
      showError('Cannot reach the server. Is it running?');
    } finally {
      btn.disabled = false; btn.textContent = 'Sign in';
    }
  });

  function showError(msg) { errBox.textContent = msg; errBox.classList.remove('d-none'); }
})();
