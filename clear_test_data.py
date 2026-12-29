import os
from db import connect

if not os.environ.get("PAYSTACK_SECRET_KEY", "").startswith("sk_test_"):
    raise SystemExit("Stopped: you are not using a test key.")
if input("Type CLEAR to delete all test payments: ") != "CLEAR":
    raise SystemExit("Nothing was deleted.")

import backup  # makes a backup first; stops here if it fails

db = connect()
db.execute("DELETE FROM payments")
db.close()
print("Test payments cleared")
