"""
Seed the database with initial data.
Run: python -m app.services.seed
"""
import asyncio
from app.core.database import AsyncSessionLocal, engine, Base
from app.core.security import hash_password
from app.models.models import Staff, Category, Product, Customer


CATEGORIES = [
    "Produce", "Dairy", "Bakery", "Meat",
    "Beverages", "Snacks", "Frozen", "Household",
]

PRODUCTS = [
    ("Organic Apples", "001", 2.49, 84, "Produce", "🍎", 10),
    ("Whole Milk 1L", "002", 1.29, 56, "Dairy", "🥛", 10),
    ("White Bread", "003", 1.99, 32, "Bakery", "🍞", 8),
    ("Chicken Breast 500g", "004", 5.49, 18, "Meat", "🍗", 5),
    ("Orange Juice 1L", "005", 2.99, 44, "Beverages", "🧃", 8),
    ("Dark Chocolate", "006", 3.49, 67, "Snacks", "🍫", 10),
    ("Cheddar Cheese 250g", "007", 4.29, 29, "Dairy", "🧀", 6),
    ("Broccoli 500g", "008", 1.79, 41, "Produce", "🥦", 8),
    ("Free Range Eggs x12", "009", 3.99, 72, "Dairy", "🥚", 10),
    ("Frozen Pizza", "010", 6.99, 23, "Frozen", "🍕", 5),
    ("Washing Powder 1kg", "011", 8.49, 14, "Household", "🧴", 5),
    ("Bananas 1kg", "012", 0.99, 3, "Produce", "🍌", 8),
    ("Unsalted Butter 250g", "013", 2.79, 38, "Dairy", "🧈", 6),
    ("Croissant", "014", 1.49, 22, "Bakery", "🥐", 5),
    ("Coca Cola 2L", "015", 2.29, 59, "Beverages", "🥤", 10),
    ("Carrots 500g", "016", 1.19, 0, "Produce", "🥕", 8),
    ("Yoghurt 500ml", "017", 1.89, 34, "Dairy", "🫙", 8),
    ("Chips 200g", "018", 2.09, 88, "Snacks", "🍟", 15),
    ("Beef Mince 500g", "019", 7.49, 12, "Meat", "🥩", 5),
    ("Broom & Dustpan", "020", 12.99, 8, "Household", "🧹", 3),
]

STAFF_MEMBERS = [
    ("Admin User",     "admin@swiftmart.com",   "Admin1234!", "admin",   "0000"),
    ("John Doe",       "john@swiftmart.com",    "John1234!",  "cashier", "1234"),
    ("Mary Wanjiru",   "mary@swiftmart.com",    "Mary1234!",  "manager", "5678"),
    ("Peter Kamau",    "peter@swiftmart.com",   "Peter1234!", "cashier", "2222"),
    ("Grace Otieno",   "grace@swiftmart.com",   "Grace1234!", "cashier", "3333"),
]

CUSTOMERS = [
    ("Alice Njoki",     "0712345678", "alice@email.com",  1240, "gold"),
    ("Bob Ochieng",     "0723456789", None,               680,  "silver"),
    ("Carol Mutua",     "0734567890", "carol@email.com",  210,  "bronze"),
    ("Diana Aoko",      "0745678901", None,               2100, "gold"),
    ("Eric Kipchoge",   "0756789012", None,               90,   "bronze"),
]


async def seed():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as db:
        # ── Categories ──
        cat_map = {}
        for cat_name in CATEGORIES:
            from sqlalchemy import select
            existing = await db.execute(
                select(Category).where(Category.name == cat_name)
            )
            if not existing.scalar_one_or_none():
                cat = Category(name=cat_name)
                db.add(cat)
                await db.flush()
                cat_map[cat_name] = cat.id
            else:
                cat_map[cat_name] = existing.scalar().id if existing else None

        await db.commit()

        # Reload cat map
        from sqlalchemy import select
        cats = (await db.execute(select(Category))).scalars().all()
        cat_map = {c.name: c.id for c in cats}

        # ── Staff ──
        for name, email, password, role, pin in STAFF_MEMBERS:
            existing = await db.execute(select(Staff).where(Staff.email == email))
            if not existing.scalar_one_or_none():
                db.add(Staff(
                    name=name, email=email,
                    hashed_password=hash_password(password),
                    role=role, pin=pin,
                ))

        # ── Products ──
        for name, barcode, price, stock, cat, emoji, low in PRODUCTS:
            existing = await db.execute(select(Product).where(Product.barcode == barcode))
            if not existing.scalar_one_or_none():
                db.add(Product(
                    name=name, barcode=barcode, price=price,
                    stock=stock, category_id=cat_map.get(cat),
                    emoji=emoji, low_stock_threshold=low,
                ))

        # ── Customers ──
        for name, phone, email, points, tier in CUSTOMERS:
            existing = await db.execute(select(Customer).where(Customer.phone == phone))
            if not existing.scalar_one_or_none():
                db.add(Customer(
                    name=name, phone=phone, email=email,
                    loyalty_points=points, tier=tier,
                ))

        await db.commit()
        print("✅ Database seeded successfully!")
        print("\nDefault staff accounts:")
        for name, email, password, role, pin in STAFF_MEMBERS:
            print(f"  {role:10} | {email:30} | password: {password} | PIN: {pin}")


if __name__ == "__main__":
    asyncio.run(seed())
