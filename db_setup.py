import sqlite3

conn = sqlite3.connect("license.db")
c = conn.cursor()

c.execute("""
CREATE TABLE IF NOT EXISTS licenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hwid TEXT UNIQUE
)
""")

conn.commit()
conn.close()

print("Database Created OK!")
