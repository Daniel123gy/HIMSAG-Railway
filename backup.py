import os, shutil, subprocess
from datetime import datetime
from db import BASE

stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
file = os.path.join(BASE, f"backup-{stamp}.sql")
with open(file, "wb") as out:
    subprocess.run(["mysqldump", "--no-tablespaces", "-h", os.environ["MYSQL_HOST"],
                    "-u", os.environ["MYSQL_USER"], os.environ["MYSQL_DATABASE"]],
                   stdout=out, check=True,
                   env={**os.environ, "MYSQL_PWD": os.environ["MYSQL_PASSWORD"]})
shutil.make_archive(os.path.join(BASE, f"photos-{stamp}"), "zip",
                    os.path.join(BASE, "static", "uploads"))
print("Backup done:", file)
