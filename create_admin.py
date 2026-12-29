from getpass import getpass
from werkzeug.security import generate_password_hash
from db import connect

db = connect()

username = input("Choose a username: ").strip()
password = getpass("Choose a password (typing is hidden): ")

if not username or len(password) < 8:
    print("Enter a username and at least 8 characters for the password.")
else:
    db.execute("INSERT INTO admins (username, password_hash) VALUES (?, ?) "
               "ON DUPLICATE KEY UPDATE password_hash = VALUES(password_hash)",
               (username, generate_password_hash(password)))
    db.commit()
    print("Admin saved")
db.close()