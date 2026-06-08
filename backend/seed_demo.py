"""
Seed script: creates a demo SQLite database with realistic sample data
containing sensitive fields for testing the masking platform.
"""

import random
import sqlite3
import sys

def compute_id_check(first17):
    weights = [7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2]
    check_codes = "10X98765432"
    total = sum(int(first17[i]) * weights[i] for i in range(17))
    return check_codes[total % 11]

def compute_luhn_check(number_str):
    digits = [int(d) for d in number_str]
    digits.reverse()
    total = 0
    for i, d in enumerate(digits):
        if i % 2 == 0:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return str((10 - (total % 10)) % 10)

def gen_phone():
    prefixes = ["130","131","132","135","136","137","138","139","150","151","152","155","156","157","158","159","180","181","182","183","185","186","187","188","189"]
    return random.choice(prefixes) + "".join(str(random.randint(0,9)) for _ in range(8))

def gen_id_card():
    regions = ["110101","310101","440305","330106","510107","320102","420106"]
    region = random.choice(regions)
    year = random.randint(1960, 2005)
    month = random.randint(1, 12)
    day = random.randint(1, 28)
    seq = f"{random.randint(0,999):03d}"
    first17 = f"{region}{year:04d}{month:02d}{day:02d}{seq}"
    return first17 + compute_id_check(first17)

def gen_bank_card():
    prefixes = ["621700","622202","622848","625802","621661","621283"]
    prefix = random.choice(prefixes)
    body = "".join(str(random.randint(0,9)) for _ in range(9))
    without_check = prefix + body
    check = compute_luhn_check(without_check)
    return without_check + check

def gen_email(name):
    domains = ["qq.com","163.com","gmail.com","outlook.com","foxmail.com"]
    return f"{name}{random.randint(1,999)}@{random.choice(domains)}"

def gen_address():
    provinces = ["北京市","上海市","广东省","浙江省","江苏省","四川省"]
    cities = ["朝阳区","浦东新区","南山区","西湖区","鼓楼区","武侯区"]
    streets = ["建国路","世纪大道","科技南路","文三路","中山路","天府大道"]
    return f"{random.choice(provinces)}{random.choice(cities)}{random.choice(streets)}{random.randint(1,200)}号"

def main():
    db_path = sys.argv[1] if len(sys.argv) > 1 else "demo_data.db"
    conn = sqlite3.connect(db_path)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY,
            name TEXT,
            phone TEXT,
            id_card TEXT,
            email TEXT,
            address TEXT,
            age INTEGER,
            gender TEXT,
            zipcode TEXT,
            register_date TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY,
            user_id INTEGER,
            phone TEXT,
            bank_card TEXT,
            amount REAL,
            order_date TEXT,
            status TEXT
        )
    """)
    conn.execute("DELETE FROM users")
    conn.execute("DELETE FROM orders")

    names = ["zhangsan","lisi","wangwu","zhaoliu","sunqi","zhouba","wujiu","zhengshi",
             "liuyi","chener","yansan","huangsi","linwu","xuliu","gaoming","chenhao"]

    users = []
    for i in range(100):
        name = random.choice(names)
        phone = gen_phone()
        id_card = gen_id_card()
        age = random.randint(18, 65)
        gender = random.choice(["M", "F"])
        zipcode = f"{random.randint(100000,999999)}"
        reg_year = random.randint(2018, 2024)
        reg_month = random.randint(1, 12)
        reg_day = random.randint(1, 28)
        reg_date = f"{reg_year:04d}-{reg_month:02d}-{reg_day:02d}"

        conn.execute(
            "INSERT INTO users (id, name, phone, id_card, email, address, age, gender, zipcode, register_date) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (i+1, name, phone, id_card, gen_email(name), gen_address(), age, gender, zipcode, reg_date)
        )
        users.append({"id": i+1, "phone": phone, "reg_date": reg_date})

    for i in range(300):
        user = random.choice(users)
        amount = round(random.uniform(10, 5000), 2)
        order_year = random.randint(2020, 2024)
        order_month = random.randint(1, 12)
        order_day = random.randint(1, 28)
        order_date = f"{order_year:04d}-{order_month:02d}-{order_day:02d}"
        status = random.choice(["completed","pending","cancelled","shipped"])

        conn.execute(
            "INSERT INTO orders (id, user_id, phone, bank_card, amount, order_date, status) VALUES (?,?,?,?,?,?,?)",
            (i+1, user["id"], user["phone"], gen_bank_card(), amount, order_date, status)
        )

    conn.commit()
    conn.close()
    print(f"Demo database created at: {db_path}")
    print("  - users: 100 rows (phone, id_card, email, address)")
    print("  - orders: 300 rows (phone, bank_card)")

if __name__ == "__main__":
    main()
