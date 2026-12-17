-- =====================================================================
-- Smart Inventory & Demand Forecasting System - MySQL 8 schema
-- Run:  mysql -u root -p < database/schema.sql
-- =====================================================================
CREATE DATABASE IF NOT EXISTS smart_inventory
    CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE smart_inventory;

-- 14.1 Users ----------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    user_id        INT AUTO_INCREMENT PRIMARY KEY,
    full_name      VARCHAR(100) NOT NULL,
    email          VARCHAR(150) NOT NULL UNIQUE,
    password_hash  VARCHAR(255) NOT NULL,
    role           ENUM('admin','inventory_manager','sales_employee')
                   NOT NULL DEFAULT 'sales_employee',
    is_active      TINYINT(1) NOT NULL DEFAULT 1,
    created_at     TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- 14.2 Categories -----------------------------------------------------
CREATE TABLE IF NOT EXISTS categories (
    category_id    INT AUTO_INCREMENT PRIMARY KEY,
    category_name  VARCHAR(100) NOT NULL UNIQUE,
    description    VARCHAR(255) NULL
) ENGINE=InnoDB;

-- 14.4 Suppliers (lead_time_days used for reorder-point calculation) ---
CREATE TABLE IF NOT EXISTS suppliers (
    supplier_id     INT AUTO_INCREMENT PRIMARY KEY,
    supplier_name   VARCHAR(150) NOT NULL,
    email           VARCHAR(150) NULL,
    phone           VARCHAR(30)  NULL,
    address         VARCHAR(255) NULL,
    lead_time_days  INT NOT NULL DEFAULT 7,
    created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_supplier_lead CHECK (lead_time_days >= 0)
) ENGINE=InnoDB;

-- 14.3 Products -------------------------------------------------------
CREATE TABLE IF NOT EXISTS products (
    product_id      INT AUTO_INCREMENT PRIMARY KEY,
    product_name    VARCHAR(150) NOT NULL,
    sku             VARCHAR(50)  NOT NULL UNIQUE,
    category_id     INT NULL,
    supplier_id     INT NULL,
    purchase_price  DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    selling_price   DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    current_stock   INT NOT NULL DEFAULT 0,
    minimum_stock   INT NOT NULL DEFAULT 10,
    image_path      VARCHAR(255) NULL,
    is_active       TINYINT(1) NOT NULL DEFAULT 1,
    created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_products_category FOREIGN KEY (category_id)
        REFERENCES categories(category_id) ON DELETE SET NULL,
    CONSTRAINT fk_products_supplier FOREIGN KEY (supplier_id)
        REFERENCES suppliers(supplier_id) ON DELETE SET NULL,
    CONSTRAINT chk_prod_prices CHECK (purchase_price >= 0 AND selling_price >= 0),
    CONSTRAINT chk_prod_stock  CHECK (current_stock >= 0 AND minimum_stock >= 0),
    INDEX idx_products_name (product_name),
    INDEX idx_products_category (category_id)
) ENGINE=InnoDB;

-- Customers -----------------------------------------------------------
CREATE TABLE IF NOT EXISTS customers (
    customer_id  INT AUTO_INCREMENT PRIMARY KEY,
    full_name    VARCHAR(120) NOT NULL,
    phone        VARCHAR(30) NULL UNIQUE,
    email        VARCHAR(150) NULL,
    address      VARCHAR(255) NULL,
    created_at   TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_customers_name (full_name)
) ENGINE=InnoDB;

-- 14.5 Sales ----------------------------------------------------------
CREATE TABLE IF NOT EXISTS sales (
    sale_id       INT AUTO_INCREMENT PRIMARY KEY,
    user_id       INT NOT NULL,
    customer_id   INT NULL,
    sale_date     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    total_amount  DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    CONSTRAINT fk_sales_user FOREIGN KEY (user_id)
        REFERENCES users(user_id) ON DELETE RESTRICT,
    CONSTRAINT fk_sales_customer FOREIGN KEY (customer_id)
        REFERENCES customers(customer_id) ON DELETE SET NULL,
    INDEX idx_sales_date (sale_date),
    INDEX idx_sales_customer (customer_id)
) ENGINE=InnoDB;

-- 14.6 Sale_Items (discount % is an ML feature) ------------------------
CREATE TABLE IF NOT EXISTS sale_items (
    sale_item_id  INT AUTO_INCREMENT PRIMARY KEY,
    sale_id       INT NOT NULL,
    product_id    INT NOT NULL,
    quantity      INT NOT NULL,
    unit_price    DECIMAL(10,2) NOT NULL,
    discount      DECIMAL(5,2) NOT NULL DEFAULT 0.00,
    subtotal      DECIMAL(12,2) NOT NULL,
    unit_cost     DECIMAL(10,2) NOT NULL DEFAULT 0.00,   -- cost at time of sale (profit)
    CONSTRAINT fk_si_sale FOREIGN KEY (sale_id)
        REFERENCES sales(sale_id) ON DELETE CASCADE,
    CONSTRAINT fk_si_product FOREIGN KEY (product_id)
        REFERENCES products(product_id) ON DELETE RESTRICT,
    CONSTRAINT chk_si_qty CHECK (quantity > 0),
    CONSTRAINT chk_si_disc CHECK (discount >= 0 AND discount <= 100),
    INDEX idx_si_product (product_id)
) ENGINE=InnoDB;

-- 14.7 Purchases ------------------------------------------------------
CREATE TABLE IF NOT EXISTS purchases (
    purchase_id    INT AUTO_INCREMENT PRIMARY KEY,
    supplier_id    INT NOT NULL,
    purchase_date  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    total_amount   DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    status         ENUM('pending','received','cancelled') NOT NULL DEFAULT 'pending',
    CONSTRAINT fk_pur_supplier FOREIGN KEY (supplier_id)
        REFERENCES suppliers(supplier_id) ON DELETE RESTRICT,
    INDEX idx_pur_date (purchase_date),
    INDEX idx_pur_status (status)
) ENGINE=InnoDB;

-- 14.8 Purchase_Items -------------------------------------------------
CREATE TABLE IF NOT EXISTS purchase_items (
    purchase_item_id  INT AUTO_INCREMENT PRIMARY KEY,
    purchase_id       INT NOT NULL,
    product_id        INT NOT NULL,
    quantity          INT NOT NULL,
    unit_cost         DECIMAL(10,2) NOT NULL,
    CONSTRAINT fk_pi_purchase FOREIGN KEY (purchase_id)
        REFERENCES purchases(purchase_id) ON DELETE CASCADE,
    CONSTRAINT fk_pi_product FOREIGN KEY (product_id)
        REFERENCES products(product_id) ON DELETE RESTRICT,
    CONSTRAINT chk_pi_qty CHECK (quantity > 0),
    CONSTRAINT chk_pi_cost CHECK (unit_cost >= 0),
    INDEX idx_pi_product (product_id)
) ENGINE=InnoDB;

-- 14.9 Forecasts ------------------------------------------------------
CREATE TABLE IF NOT EXISTS forecasts (
    forecast_id         INT AUTO_INCREMENT PRIMARY KEY,
    product_id          INT NOT NULL,
    forecast_date       DATE NOT NULL,
    predicted_quantity  DECIMAL(10,2) NOT NULL,
    model_name          VARCHAR(50) NOT NULL,
    created_at          TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_fc_product FOREIGN KEY (product_id)
        REFERENCES products(product_id) ON DELETE CASCADE,
    INDEX idx_fc_product_date (product_id, forecast_date)
) ENGINE=InnoDB;

-- 14.10 Inventory_Transactions ---------------------------------------
-- quantity is SIGNED: positive = stock in, negative = stock out
CREATE TABLE IF NOT EXISTS inventory_transactions (
    transaction_id     INT AUTO_INCREMENT PRIMARY KEY,
    product_id         INT NOT NULL,
    transaction_type   ENUM('purchase','sale','adjustment','return') NOT NULL,
    quantity           INT NOT NULL,
    transaction_date   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    reference_id       INT NULL,
    notes              VARCHAR(255) NULL,
    CONSTRAINT fk_it_product FOREIGN KEY (product_id)
        REFERENCES products(product_id) ON DELETE CASCADE,
    INDEX idx_it_product_date (product_id, transaction_date)
) ENGINE=InnoDB;

-- ML model evaluation history (Section 11.5 model comparison) ----------
CREATE TABLE IF NOT EXISTS ml_model_runs (
    run_id         INT AUTO_INCREMENT PRIMARY KEY,
    model_name     VARCHAR(50) NOT NULL,
    mae            DECIMAL(12,4) NULL,
    rmse           DECIMAL(12,4) NULL,
    mape           DECIMAL(12,4) NULL,
    train_rows     INT NOT NULL DEFAULT 0,
    test_rows      INT NOT NULL DEFAULT 0,
    is_selected    TINYINT(1) NOT NULL DEFAULT 0,
    artifact_path  VARCHAR(255) NULL,
    trained_at     TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- Returns / refunds ----------------------------------------------------
CREATE TABLE IF NOT EXISTS sale_returns (
    return_id     INT AUTO_INCREMENT PRIMARY KEY,
    sale_id       INT NOT NULL,
    user_id       INT NOT NULL,
    return_date   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    total_refund  DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    reason        VARCHAR(255) NOT NULL,
    CONSTRAINT fk_ret_sale FOREIGN KEY (sale_id)
        REFERENCES sales(sale_id) ON DELETE RESTRICT,
    CONSTRAINT fk_ret_user FOREIGN KEY (user_id)
        REFERENCES users(user_id) ON DELETE RESTRICT,
    INDEX idx_returns_date (return_date),
    INDEX idx_returns_sale (sale_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS sale_return_items (
    return_item_id  INT AUTO_INCREMENT PRIMARY KEY,
    return_id       INT NOT NULL,
    sale_item_id    INT NOT NULL,
    product_id      INT NOT NULL,
    quantity        INT NOT NULL,
    refund_amount   DECIMAL(12,2) NOT NULL,
    restocked       TINYINT(1) NOT NULL DEFAULT 1,
    CONSTRAINT fk_ri_return FOREIGN KEY (return_id)
        REFERENCES sale_returns(return_id) ON DELETE CASCADE,
    CONSTRAINT fk_ri_sale_item FOREIGN KEY (sale_item_id)
        REFERENCES sale_items(sale_item_id) ON DELETE RESTRICT,
    CONSTRAINT fk_ri_product FOREIGN KEY (product_id)
        REFERENCES products(product_id) ON DELETE RESTRICT,
    CONSTRAINT chk_ri_qty CHECK (quantity > 0),
    INDEX idx_ri_return (return_id),
    INDEX idx_ri_sale_item (sale_item_id)
) ENGINE=InnoDB;

-- Audit trail -----------------------------------------------------------
CREATE TABLE IF NOT EXISTS audit_logs (
    log_id      INT AUTO_INCREMENT PRIMARY KEY,
    user_id     INT NULL,
    user_name   VARCHAR(150) NOT NULL DEFAULT 'system',
    action      VARCHAR(40)  NOT NULL,
    entity      VARCHAR(40)  NOT NULL,
    entity_id   INT NULL,
    details     TEXT NULL,
    ip_address  VARCHAR(64) NULL,
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_audit_user FOREIGN KEY (user_id)
        REFERENCES users(user_id) ON DELETE SET NULL,
    INDEX idx_audit_created (created_at),
    INDEX idx_audit_entity (entity, entity_id)
) ENGINE=InnoDB;
