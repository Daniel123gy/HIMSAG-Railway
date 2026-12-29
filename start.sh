#!/bin/sh
set -e
# Create the MySQL tables (and seed categories from database.db) before serving.
python database.py
exec gunicorn -b 0.0.0.0:$PORT -w 1 app:app
