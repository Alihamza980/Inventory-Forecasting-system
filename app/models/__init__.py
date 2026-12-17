"""Import every model so Base.metadata knows all tables."""
from app.models.audit import AuditLog  # noqa: F401
from app.models.catalog import Category, Product, Supplier  # noqa: F401
from app.models.customer import Customer  # noqa: F401
from app.models.forecast import Forecast, MLModelRun  # noqa: F401
from app.models.returns import SaleReturn, SaleReturnItem  # noqa: F401
from app.models.transactions import (InventoryTransaction, Purchase, PurchaseItem,  # noqa: F401
                                     Sale, SaleItem)
from app.models.user import User  # noqa: F401
