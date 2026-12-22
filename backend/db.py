import os
import mysql.connector
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SSL_CA = os.path.join(BASE_DIR, "isrgrootx1.pem")


def get_db_connection():
    db_host = os.getenv("DB_HOST")

    connection_settings = {
        "host": db_host,
        "port": int(os.getenv("DB_PORT", 3306)),
        "user": os.getenv("DB_USER"),
        "password": os.getenv("DB_PASSWORD"),
        "database": os.getenv("DB_NAME")
    }

    if db_host and db_host != "localhost" and db_host != "127.0.0.1":
        connection_settings.update({
            "ssl_ca": SSL_CA,
            "ssl_verify_cert": True,
            "ssl_verify_identity": True
        })

    return mysql.connector.connect(**connection_settings)