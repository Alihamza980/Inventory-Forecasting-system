"""Server-rendered HTML pages (the UI itself talks to the JSON API with fetch)."""
from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from app.core.config import settings
from app.core.constants import ROLE_ADMIN, ROLE_MANAGER, ROLE_SALES
from app.core.deps import get_optional_user
from app.models.user import User

router = APIRouter(include_in_schema=False)
templates = Jinja2Templates(directory=str(settings.BASE_DIR / "frontend" / "templates"))

ALL = (ROLE_ADMIN, ROLE_MANAGER, ROLE_SALES)
STAFF = (ROLE_ADMIN, ROLE_MANAGER)

# key, label, icon, roles allowed
PAGES = [
    ("dashboard", "Dashboard", "bi-speedometer2", ALL),
    ("products", "Products", "bi-box-seam", ALL),
    ("customers", "Customers", "bi-person-lines-fill", ALL),
    ("categories", "Categories", "bi-tags", STAFF),
    ("suppliers", "Suppliers", "bi-truck", STAFF),
    ("inventory", "Inventory", "bi-boxes", STAFF),
    ("sales", "Sales", "bi-cart-check", ALL),
    ("returns", "Returns", "bi-arrow-return-left", ALL),
    ("purchases", "Purchases", "bi-bag-plus", STAFF),
    ("profit", "Profit & Margin", "bi-cash-coin", STAFF),
    ("forecasting", "AI Forecasting", "bi-graph-up-arrow", STAFF),
    ("reports", "Reports", "bi-file-earmark-bar-graph", STAFF),
    ("audit", "Audit Log", "bi-shield-check", (ROLE_ADMIN,)),
    ("users", "Users", "bi-people", (ROLE_ADMIN,)),
]
TITLES = {k: label for k, label, _, _ in PAGES}


def _nav(user: User) -> list[dict]:
    return [{"key": k, "label": l, "icon": i, "url": f"/{k}"} for k, l, i, roles in PAGES
            if user.role in roles]


def _render(page: str, request: Request, user: User | None):
    if user is None:
        return RedirectResponse("/login", status_code=303)
    allowed = next(roles for k, _, _, roles in PAGES if k == page)
    if user.role not in allowed:
        return RedirectResponse("/dashboard", status_code=303)
    return templates.TemplateResponse(request, f"{page}.html", {
        "user": user, "nav": _nav(user), "active": page, "page_title": TITLES[page],
        "app_name": settings.APP_NAME, "currency": settings.CURRENCY_SYMBOL})


@router.get("/")
def index(user: User | None = Depends(get_optional_user)):
    return RedirectResponse("/dashboard" if user else "/login", status_code=303)


@router.get("/login")
def login_page(request: Request, user: User | None = Depends(get_optional_user)):
    if user:
        return RedirectResponse("/dashboard", status_code=303)
    return templates.TemplateResponse(request, "login.html", {"app_name": settings.APP_NAME})


def _make(page: str):
    def view(request: Request, user: User | None = Depends(get_optional_user)):
        return _render(page, request, user)
    view.__name__ = f"page_{page}"
    return view


for _key, *_ in PAGES:
    router.add_api_route(f"/{_key}", _make(_key), methods=["GET"])
