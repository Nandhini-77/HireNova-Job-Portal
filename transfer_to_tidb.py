import os
import mysql.connector
from dotenv import load_dotenv
from getpass import getpass

load_dotenv()

print("Connecting to local MySQL...")

local_db = mysql.connector.connect(
    host=os.getenv("DB_HOST"),
    user=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD"),
    database=os.getenv("DB_NAME")
)

print("Local MySQL connected!")

tidb_password = input("Enter TiDB Cloud password: ")

cloud_db = mysql.connector.connect(
    host="gateway01.ap-northeast-1.prod.aws.tidbcloud.com",
    port=4000,
    user="3Z8rhttJ6tz2ZwW.root",
    password=tidb_password,
    database="jobportal",
    ssl_ca=r"C:\Users\nandh\Downloads\isrgrootx1.pem",
    ssl_verify_cert=True,
    ssl_verify_identity=True
)

print("TiDB Cloud connected!")

local_cursor = local_db.cursor()
cloud_cursor = cloud_db.cursor()

try:
    cloud_cursor.execute("SET FOREIGN_KEY_CHECKS = 0")

    local_cursor.execute("SHOW TABLES")
    tables = [row[0] for row in local_cursor.fetchall()]

    for table in tables:
        print(f"\nTransferring: {table}")

        local_cursor.execute(f"SELECT * FROM `{table}`")
        rows = local_cursor.fetchall()

        columns = [column[0] for column in local_cursor.description]

        cloud_cursor.execute(f"SHOW COLUMNS FROM `{table}`")
        cloud_columns = [row[0] for row in cloud_cursor.fetchall()]

        if columns != cloud_columns:
            raise Exception(f"Column mismatch in {table}")

        if not rows:
            print("No records found.")
            continue

        placeholders = ", ".join(["%s"] * len(columns))
        column_names = ", ".join(f"`{col}`" for col in columns)

        query = (
            f"INSERT INTO `{table}` ({column_names}) "
            f"VALUES ({placeholders})"
        )

        cloud_cursor.executemany(query, rows)
        cloud_db.commit()

        print(f"Transferred {len(rows)} records.")

    print("\nHireNova database transfer completed!")

finally:
    try:
        cloud_cursor.execute("SET FOREIGN_KEY_CHECKS = 1")
        cloud_db.commit()
    except Exception:
        pass

    local_cursor.close()
    cloud_cursor.close()
    local_db.close()
    cloud_db.close()