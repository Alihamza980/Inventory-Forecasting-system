from tests.conftest import PASSWORDS


def test_login_success_sets_cookie(anon):
    r = anon.post("/api/auth/login", json={"email": "admin@t.com", "password": PASSWORDS["admin"]})
    assert r.status_code == 200
    assert r.json()["user"]["role"] == "admin"
    assert "si_access_token" in r.cookies
    assert "password_hash" not in r.text


def test_login_wrong_password(anon):
    r = anon.post("/api/auth/login", json={"email": "admin@t.com", "password": "wrong"})
    assert r.status_code == 401


def test_login_unknown_email_same_message(anon):
    a = anon.post("/api/auth/login", json={"email": "nobody@t.com", "password": "x"})
    b = anon.post("/api/auth/login", json={"email": "admin@t.com", "password": "x"})
    assert a.status_code == b.status_code == 401 and a.json() == b.json()


def test_lockout_after_repeated_failures(anon):
    for _ in range(5):
        anon.post("/api/auth/login", json={"email": "sales@t.com", "password": "bad"})
    r = anon.post("/api/auth/login", json={"email": "sales@t.com", "password": PASSWORDS["sales"]})
    assert r.status_code == 429


def test_protected_endpoint_requires_auth(anon):
    assert anon.get("/api/products").status_code == 401
    assert anon.get("/api/dashboard/summary").status_code == 401


def test_pages_redirect_to_login(anon):
    r = anon.get("/dashboard", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"


def test_inactive_user_cannot_login(admin, anon):
    users = admin.get("/api/users").json()
    seller = next(u for u in users if u["role"] == "sales_employee")
    assert admin.put(f"/api/users/{seller['user_id']}", json={"is_active": False}).status_code == 200
    r = anon.post("/api/auth/login", json={"email": "sales@t.com", "password": PASSWORDS["sales"]})
    assert r.status_code == 401


def test_change_password(sales):
    r = sales.post("/api/auth/change-password",
                   json={"current_password": PASSWORDS["sales"], "new_password": "NewPass1x"})
    assert r.status_code == 200
    weak = sales.post("/api/auth/change-password",
                      json={"current_password": "NewPass1x", "new_password": "weak"})
    assert weak.status_code == 422


def test_role_based_access(sales, manager, admin):
    assert sales.get("/api/users").status_code == 403
    assert manager.get("/api/users").status_code == 403
    assert admin.get("/api/users").status_code == 200
    assert sales.get("/api/inventory/alerts").status_code == 403
    assert sales.get("/api/forecast/model").status_code == 403
    assert sales.get("/api/purchases").status_code == 403
    assert manager.get("/api/forecast/model").status_code == 200
    assert sales.get("/api/products").status_code == 200


def test_page_access_by_role(sales, admin):
    assert sales.get("/users", follow_redirects=False).status_code == 303
    assert admin.get("/users").status_code == 200
    assert sales.get("/sales").status_code == 200


def test_cannot_remove_last_admin(admin):
    me = admin.get("/api/auth/me").json()
    r = admin.put(f"/api/users/{me['user_id']}", json={"role": "sales_employee"})
    assert r.status_code == 400


def test_user_creation_validation(admin):
    bad = admin.post("/api/users", json={"full_name": "X Y", "email": "not-an-email",
                                         "password": "Passw0rdX", "role": "admin"})
    assert bad.status_code == 422
    ok = admin.post("/api/users", json={"full_name": "New User", "email": "NEW@t.com",
                                        "password": "Passw0rdX", "role": "sales_employee"})
    assert ok.status_code == 201 and ok.json()["email"] == "new@t.com"
    dup = admin.post("/api/users", json={"full_name": "New User", "email": "new@t.com",
                                         "password": "Passw0rdX", "role": "sales_employee"})
    assert dup.status_code == 409
