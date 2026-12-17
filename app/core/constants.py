"""Application-wide constants."""
ROLE_ADMIN = "admin"
ROLE_MANAGER = "inventory_manager"
ROLE_SALES = "sales_employee"
ROLES = (ROLE_ADMIN, ROLE_MANAGER, ROLE_SALES)
STAFF_ROLES = (ROLE_ADMIN, ROLE_MANAGER)  # roles allowed to manage inventory

TX_TYPES = ("purchase", "sale", "adjustment", "return")
PURCHASE_STATUSES = ("pending", "received", "cancelled")
