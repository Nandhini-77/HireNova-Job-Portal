import os
import mysql.connector
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def get_db_connection():

    db_host = os.getenv("DB_HOST")

    connection_config = {
        "host": db_host,
        "port": int(os.getenv("DB_PORT", "3306")),
        "user": os.getenv("DB_USER"),
        "password": os.getenv("DB_PASSWORD"),
        "database": os.getenv("DB_NAME"),
        "connection_timeout": 20
    }

    # Enable SSL for cloud TiDB connections
    if db_host not in ("localhost", "127.0.0.1"):

        ssl_ca = os.path.join(
            BASE_DIR,
            "certs",
            "isrgrootx1.pem"
        )

        if not os.path.exists(ssl_ca):
            raise FileNotFoundError(
                "TiDB SSL certificate not found: " + ssl_ca
            )

        connection_config.update({
            "ssl_ca": ssl_ca,
            "ssl_verify_cert": True,
            "ssl_verify_identity": True
        })

    connection = mysql.connector.connect(**connection_config)

    return connection