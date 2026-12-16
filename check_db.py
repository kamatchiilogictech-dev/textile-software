import sqlite3

c = sqlite3.connect(r"dist\license_db.sqlite")
tables = c.execute("select name from sqlite_master where type='table'").fetchall()

for (name,) in tables:
    print("TABLE:", name)
    for row in c.execute(f"select * from {name}").fetchall():
        print("   ", row)