"""database.py — Complete schema with all new models"""
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, Text, ForeignKey, Boolean, text
from sqlalchemy.orm import declarative_base, sessionmaker, relationship
from datetime import datetime
import sys, os

if getattr(sys, "frozen", False):
    _DATA_DIR = os.path.dirname(sys.executable)
else:
    _DATA_DIR = os.path.dirname(os.path.abspath(__file__))

_DB_PATH = os.path.join(_DATA_DIR, "business.db")
DATABASE_URL = f"sqlite:///{_DB_PATH}"
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class Category(Base):
    __tablename__ = "categories"
    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False, unique=True)
    products = relationship("Product", back_populates="category")

class Product(Base):
    __tablename__ = "products"
    id = Column(Integer, primary_key=True)
    name = Column(String(200), nullable=False)
    sku = Column(String(100), unique=True, index=True, nullable=True)
    barcode = Column(String(100), nullable=True)
    category_id = Column(Integer, ForeignKey("categories.id"), nullable=True)
    cost_price = Column(Float, default=0.0)
    selling_price = Column(Float, default=0.0)
    quantity = Column(Float, default=0.0)
    unit = Column(String(50), default="قطعة")
    low_stock_threshold = Column(Float, default=5.0)
    is_active = Column(Boolean, default=True)
    image_data = Column(Text, nullable=True)   # base64 data URI stored directly
    production_date = Column(String(20), nullable=True)  # YYYY-MM-DD
    expiry_date     = Column(String(20), nullable=True)  # YYYY-MM-DD
    created_at = Column(DateTime, default=datetime.utcnow)
    category = relationship("Category", back_populates="products")
    sale_items = relationship("SaleItem", back_populates="product")
    stock_moves = relationship("StockMovement", back_populates="product")

class Customer(Base):
    __tablename__ = "customers"
    id = Column(Integer, primary_key=True)
    name = Column(String(200), nullable=False)
    phone = Column(String(50), nullable=True)
    address = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)
    credit_limit = Column(Float, default=0.0)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    sales = relationship("Sale", back_populates="customer")
    debt_payments = relationship("DebtPayment", back_populates="customer")

class Shift(Base):
    __tablename__ = "shifts"
    id = Column(Integer, primary_key=True)
    cashier = Column(String(100), nullable=False)
    opening_cash = Column(Float, default=0.0)
    closing_cash = Column(Float, nullable=True)
    expected_cash = Column(Float, nullable=True)
    cash_difference = Column(Float, nullable=True)
    total_sales = Column(Float, default=0.0)
    sales_count = Column(Integer, default=0)
    notes = Column(Text, nullable=True)
    status = Column(String(20), default="open")
    opened_at = Column(DateTime, default=datetime.utcnow)
    closed_at = Column(DateTime, nullable=True)
    sales = relationship("Sale", back_populates="shift")

class Sale(Base):
    __tablename__ = "sales"
    id = Column(Integer, primary_key=True)
    invoice_number = Column(String(50), unique=True, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=True)
    customer_name = Column(String(200), nullable=True)
    customer_phone = Column(String(50), nullable=True)
    subtotal = Column(Float, default=0.0)
    discount = Column(Float, default=0.0)
    tax = Column(Float, default=0.0)
    total = Column(Float, default=0.0)
    amount_paid = Column(Float, default=0.0)
    change_due = Column(Float, default=0.0)
    debt_amount = Column(Float, default=0.0)
    payment_method = Column(String(50), default="نقدي")
    notes = Column(Text, nullable=True)
    status = Column(String(50), default="مكتملة")
    cashier = Column(String(100), nullable=True)
    shift_id = Column(Integer, ForeignKey("shifts.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    items   = relationship("SaleItem",   back_populates="sale",   cascade="all, delete")
    returns = relationship("SaleReturn", back_populates="sale",   cascade="all, delete")
    customer = relationship("Customer", back_populates="sales")
    shift = relationship("Shift", back_populates="sales")

class SaleItem(Base):
    __tablename__ = "sale_items"
    id = Column(Integer, primary_key=True)
    sale_id = Column(Integer, ForeignKey("sales.id"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    product_name = Column(String(200))
    quantity = Column(Float, default=1.0)
    unit_price = Column(Float, default=0.0)
    cost_price = Column(Float, default=0.0)
    discount = Column(Float, default=0.0)
    total = Column(Float, default=0.0)
    sale         = relationship("Sale",       back_populates="items")
    return_items = relationship("SaleReturnItem", back_populates="sale_item")
    product = relationship("Product", back_populates="sale_items")

class SaleReturn(Base):
    """Tracks partial or full returns on a sale."""
    __tablename__ = "sale_returns"
    id              = Column(Integer, primary_key=True)
    sale_id         = Column(Integer, ForeignKey("sales.id"), nullable=False)
    invoice_number  = Column(String(50), unique=True, index=True)
    reason          = Column(Text, nullable=True)
    refund_amount   = Column(Float, default=0.0)
    refund_method   = Column(String(50), default="نقدي")
    created_at      = Column(DateTime, default=datetime.utcnow)
    created_by      = Column(String(100), nullable=True)
    items           = relationship("SaleReturnItem", back_populates="return_record", cascade="all, delete")
    sale            = relationship("Sale", back_populates="returns")

class SaleReturnItem(Base):
    __tablename__ = "sale_return_items"
    id              = Column(Integer, primary_key=True)
    return_id       = Column(Integer, ForeignKey("sale_returns.id"), nullable=False)
    sale_item_id    = Column(Integer, ForeignKey("sale_items.id"), nullable=False)
    product_id      = Column(Integer, ForeignKey("products.id"), nullable=False)
    product_name    = Column(String(200))
    quantity        = Column(Float, default=0.0)
    unit_price      = Column(Float, default=0.0)
    total           = Column(Float, default=0.0)
    return_record   = relationship("SaleReturn", back_populates="items")
    sale_item       = relationship("SaleItem", back_populates="return_items")

class DebtPayment(Base):
    __tablename__ = "debt_payments"
    id = Column(Integer, primary_key=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    sale_id = Column(Integer, ForeignKey("sales.id"), nullable=True)
    amount = Column(Float, default=0.0)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    customer = relationship("Customer", back_populates="debt_payments")

class Expense(Base):
    __tablename__ = "expenses"
    id = Column(Integer, primary_key=True)
    title = Column(String(200), nullable=False)
    category = Column(String(100), default="عام")
    amount = Column(Float, default=0.0)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

class StockMovement(Base):
    __tablename__ = "stock_movements"
    id = Column(Integer, primary_key=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    move_type = Column(String(50))
    quantity = Column(Float, default=0.0)
    reference = Column(String(200), nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    product = relationship("Product", back_populates="stock_moves")

class Supplier(Base):
    __tablename__ = "suppliers"
    id = Column(Integer, primary_key=True)
    name = Column(String(200), nullable=False)
    phone = Column(String(50), nullable=True)
    address = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    purchase_orders = relationship("PurchaseOrder", back_populates="supplier")

class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"
    id = Column(Integer, primary_key=True)
    order_number = Column(String(50), unique=True, index=True)
    supplier_id = Column(Integer, ForeignKey("suppliers.id"), nullable=True)
    supplier_name = Column(String(200), nullable=True)
    total = Column(Float, default=0.0)
    amount_paid = Column(Float, default=0.0)
    notes = Column(Text, nullable=True)
    status = Column(String(50), default="مكتملة")
    created_at = Column(DateTime, default=datetime.utcnow)
    supplier = relationship("Supplier", back_populates="purchase_orders")
    items = relationship("PurchaseOrderItem", back_populates="order", cascade="all, delete")

class PurchaseOrderItem(Base):
    __tablename__ = "purchase_order_items"
    id = Column(Integer, primary_key=True)
    order_id = Column(Integer, ForeignKey("purchase_orders.id"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=True)
    product_name = Column(String(200))
    quantity = Column(Float, default=1.0)
    unit_cost = Column(Float, default=0.0)
    total = Column(Float, default=0.0)
    order = relationship("PurchaseOrder", back_populates="items")

class BusinessSettings(Base):
    __tablename__ = "business_settings"
    id = Column(Integer, primary_key=True)
    business_name = Column(String(200), default="متجري")
    owner_name = Column(String(200), default="")
    address = Column(Text, default="بنغازي، ليبيا")
    phone = Column(String(100), default="")
    tax_rate = Column(Float, default=0.0)
    currency = Column(String(20), default="د.ل")
    invoice_footer = Column(Text, default="شكراً لتعاملكم معنا")
    pin_code = Column(String(10), default="")
    sales_target = Column(Float, default=0.0)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def _safe_add_column(conn, table: str, column: str, col_type: str):
    """Add a column if it doesn't already exist — SQLAlchemy 2.x requires text()."""
    try:
        conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {col_type}"))
        conn.commit()
    except Exception:
        pass   # column already exists — fine


def init_db():
    Base.metadata.create_all(bind=engine)

    # ── Migrate existing databases — add columns that may be missing ───────────
    with engine.connect() as conn:
        # Sale table — columns added after initial release
        _safe_add_column(conn, "sales", "debt_amount",    "FLOAT DEFAULT 0.0")
        _safe_add_column(conn, "sales", "cashier",        "VARCHAR(100)")
        _safe_add_column(conn, "sales", "shift_id",       "INTEGER")
        _safe_add_column(conn, "sales", "customer_id",    "INTEGER")
        _safe_add_column(conn, "sales", "customer_phone", "VARCHAR(50)")
        # Product table — image + dates
        _safe_add_column(conn, "products", "image_data",       "TEXT")
        _safe_add_column(conn, "products", "production_date",  "VARCHAR(20)")
        _safe_add_column(conn, "products", "expiry_date",      "VARCHAR(20)")
        # Create returns tables if not exist (new tables, not columns)
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS sale_returns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sale_id INTEGER REFERENCES sales(id),
                invoice_number VARCHAR(50) UNIQUE,
                reason TEXT,
                refund_amount FLOAT DEFAULT 0.0,
                refund_method VARCHAR(50) DEFAULT 'نقدي',
                created_at DATETIME,
                created_by VARCHAR(100)
            )
        """))
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS sale_return_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                return_id INTEGER REFERENCES sale_returns(id),
                sale_item_id INTEGER REFERENCES sale_items(id),
                product_id INTEGER REFERENCES products(id),
                product_name VARCHAR(200),
                quantity FLOAT DEFAULT 0.0,
                unit_price FLOAT DEFAULT 0.0,
                total FLOAT DEFAULT 0.0
            )
        """))
        # BusinessSettings
        _safe_add_column(conn, "business_settings", "sales_target", "FLOAT DEFAULT 0.0")
        # Verify shifts table has all columns (it's new so create_all handles it,
        # but add safety net in case of partial old schema)
        _safe_add_column(conn, "shifts", "total_sales",    "FLOAT DEFAULT 0.0")
        _safe_add_column(conn, "shifts", "sales_count",    "INTEGER DEFAULT 0")

    # ── Seed data ──────────────────────────────────────────────────────────────
    db = SessionLocal()
    if not db.query(BusinessSettings).first():
        db.add(BusinessSettings())
        db.commit()
    for cat_name in ["عام","إلكترونيات","ملابس","مواد غذائية","أدوات منزلية","أدوية وصيدلة","مستحضرات تجميل","مخبوزات ومعجنات"]:
        if not db.query(Category).filter_by(name=cat_name).first():
            db.add(Category(name=cat_name))
    db.commit()
    db.close()
