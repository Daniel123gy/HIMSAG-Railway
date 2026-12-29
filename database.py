"""Creates the MySQL tables. Safe to run again. Adds no sample nominees."""
import os, sqlite3
from db import connect, BASE

END = " ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
TABLES = [
    "categories (id INT AUTO_INCREMENT PRIMARY KEY, name VARCHAR(200) NOT NULL UNIQUE,"
    " active INT NOT NULL DEFAULT 1, position INT NOT NULL DEFAULT 0)",
    "nominees (id INT AUTO_INCREMENT PRIMARY KEY, code VARCHAR(50) NOT NULL UNIQUE,"
    " name VARCHAR(200) NOT NULL, category_id INT NOT NULL, photo VARCHAR(100),"
    " active INT NOT NULL DEFAULT 1, FOREIGN KEY (category_id) REFERENCES categories(id))",
    "payments (id INT AUTO_INCREMENT PRIMARY KEY, reference VARCHAR(100) NOT NULL UNIQUE,"
    " nominee_id INT, category_id INT, votes INT, amount BIGINT, fees BIGINT DEFAULT 0,"
    " channel VARCHAR(20) DEFAULT 'web', status VARCHAR(30) DEFAULT 'pending',"
    " created DATETIME DEFAULT CURRENT_TIMESTAMP,"
    " INDEX (nominee_id, status, votes), INDEX (status, created))",
    "admins (id INT AUTO_INCREMENT PRIMARY KEY, username VARCHAR(100) NOT NULL UNIQUE,"
    " password_hash VARCHAR(255) NOT NULL)",
    "audit_log (id INT AUTO_INCREMENT PRIMARY KEY, admin VARCHAR(100),"
    " action VARCHAR(500), time DATETIME DEFAULT CURRENT_TIMESTAMP)",
    "settings (`key` VARCHAR(50) PRIMARY KEY, value VARCHAR(200))",
]

db = connect()
for table in TABLES:
    db.execute("CREATE TABLE IF NOT EXISTS " + table + END)
db.execute("INSERT IGNORE INTO settings VALUES ('open', '0'), ('closes_at', '')")

old = os.path.join(BASE, "database.db")  # copy categories only, once
count = db.execute("SELECT COUNT(*) AS n FROM categories").fetchone()["n"]
if count == 0 and os.path.exists(old):
    source = sqlite3.connect(old)
    rows = source.execute("SELECT id, name, active, position FROM categories").fetchall()
    source.close()
    for row in rows:
        db.execute("INSERT INTO categories VALUES (?, ?, ?, ?)", row)
    print("Categories copied:", len(rows))
db.close()
print("MySQL tables ready")
