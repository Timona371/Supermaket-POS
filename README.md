# SwiftMart POS — FastAPI Backend

## Project Structure

```
app/
├── main.py                      ← FastAPI app, CORS, routers
├── core/
│   ├── config.py                ← Settings from .env
│   ├── database.py              ← Async PostgreSQL engine
│   └── security.py              ← JWT, bcrypt, role guards
├── models/models.py             ← All 7 DB tables
├── schemas/schemas.py           ← All Pydantic schemas
├── routers/
│   ├── auth.py                  ← Login, PIN login, setup
│   ├── products.py              ← Full product CRUD + barcode + stock
│   ├── transactions.py          ← Checkout, void, history
│   ├── customers.py             ← Loyalty members
│   ├── staff.py                 ← Staff management
│   └── reports.py               ← Daily summary, sales, inventory
└── services/
    └── seed.py                  ← Sample data seeder
```

## Quick Start

```bash
# 1. Install dependencies
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# 2. Set up environment
cp .env.example .env
# Edit .env — set your DATABASE_URL and SECRET_KEY

# 3. Create PostgreSQL database
createdb swiftmart
# or: psql -c "CREATE DATABASE swiftmart;"

# 4. Run migrations
alembic init alembic
# Edit alembic/env.py to import Base from app.core.database
alembic revision --autogenerate -m "init"
alembic upgrade head

# 5. Seed sample data
python -m app.services.seed

# 6. Start the server
uvicorn app.main:app --reload --port 8000
# → API docs at http://localhost:8000/docs
```

## API Endpoints

### Auth
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | /api/auth/login | Email + password login |
| POST | /api/auth/login/pin | 4-digit PIN login (fast cashier login) |
| GET | /api/auth/me | Get current staff info |
| POST | /api/auth/setup | First-time admin setup |

### Products
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | /api/products | List all products (search, filter) |
| GET | /api/products/barcode/{code} | Barcode scanner lookup |
| POST | /api/products | Add new product |
| PATCH | /api/products/{id} | Update product (manager) |
| POST | /api/products/{id}/stock | Adjust stock level |
| GET | /api/products/{id}/movements | Stock movement history |
| DELETE | /api/products/{id} | Deactivate product (manager) |

### Transactions
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | /api/transactions | Process checkout / sale |
| GET | /api/transactions | Transaction history |
| GET | /api/transactions/{id} | Get receipt data |
| POST | /api/transactions/{id}/void | Void transaction (manager) |

### Customers
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | /api/customers | List loyalty members |
| GET | /api/customers/lookup/{phone} | Look up by phone at checkout |
| POST | /api/customers | Enrol new member |
| PATCH | /api/customers/{id} | Update details |
| POST | /api/customers/{id}/points/redeem | Redeem points |
| GET | /api/customers/{id}/history | Purchase history |

### Reports
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | /api/reports/daily | Today's full summary |
| GET | /api/reports/sales?days=7 | Sales trend (1–90 days) |
| GET | /api/reports/inventory | Stock valuation report |
| GET | /api/reports/staff-performance | Revenue per cashier |

### Staff
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | /api/staff | List all staff (manager) |
| POST | /api/staff | Create staff account (manager) |
| PATCH | /api/staff/{id} | Update staff |
| DELETE | /api/staff/{id} | Deactivate account (admin) |
| GET | /api/staff/{id}/sales-summary | Staff performance |

## Default Login Credentials (after seeding)

| Role | Email | Password | PIN |
|------|-------|----------|-----|
| Admin | admin@swiftmart.com | Admin1234! | 0000 |
| Manager | mary@swiftmart.com | Mary1234! | 5678 |
| Cashier | john@swiftmart.com | John1234! | 1234 |
| Cashier | peter@swiftmart.com | Peter1234! | 2222 |
| Cashier | grace@swiftmart.com | Grace1234! | 3333 |

## Role Permissions

| Action | Cashier | Manager | Admin |
|--------|---------|---------|-------|
| Login & checkout | ✅ | ✅ | ✅ |
| Add products | ✅ | ✅ | ✅ |
| Update products | ❌ | ✅ | ✅ |
| Void transactions | ❌ | ✅ | ✅ |
| View reports | ✅ | ✅ | ✅ |
| Manage staff | ❌ | ✅ | ✅ |
| Change roles | ❌ | ❌ | ✅ |
| Deactivate staff | ❌ | ❌ | ✅ |

## Deploy to Railway

```bash
# railway.toml
[build]
builder = "nixpacks"

[deploy]
startCommand = "uvicorn app.main:app --host 0.0.0.0 --port $PORT"
```

Add all .env variables in Railway's environment panel.
PostgreSQL: add a Railway PostgreSQL plugin and copy the DATABASE_URL.
