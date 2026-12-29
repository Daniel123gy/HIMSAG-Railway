"""One place for the MySQL connection."""
import os
import pymysql
from pymysql.constants import FIELD_TYPE
from pymysql.converters import conversions
from dotenv import load_dotenv

BASE = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE, ".env"))

conv = conversions.copy()
conv[FIELD_TYPE.DATETIME] = str  # dates as text, as before
conv[FIELD_TYPE.NEWDECIMAL] = lambda s: float(s) if "." in s else int(s)


class Database:
    def __init__(self):
        self.con = pymysql.connect(
            host=os.environ["MYSQL_HOST"], user=os.environ["MYSQL_USER"],
            password=os.environ["MYSQL_PASSWORD"], database=os.environ["MYSQL_DATABASE"],
            charset="utf8mb4", autocommit=True, conv=conv, connect_timeout=10,
            init_command="SET time_zone = '+00:00'",  # Ghana time
            cursorclass=pymysql.cursors.DictCursor)

    def execute(self, sql, params=()):
        cur = self.con.cursor()
        cur.execute(sql.replace("?", "%s"), params)
        return cur

    def commit(self):
        pass  # every statement is saved immediately

    def close(self):
        self.con.close()


def connect():
    return Database()


def query(sql, params=()):
    db = connect()
    try:
        return db.execute(sql, params).fetchall()
    finally:
        db.close()
