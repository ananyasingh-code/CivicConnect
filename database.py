
import sqlite3

DATABASE_NAME = "civicconnect.db"


def get_db_connection():
    connection = sqlite3.connect(DATABASE_NAME)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database():
    connection = get_db_connection()

    cursor = connection.cursor()

    # Users Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Complaints Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS complaints (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tracking_id TEXT UNIQUE NOT NULL,
            user_id INTEGER,
            category TEXT NOT NULL,
            description TEXT NOT NULL,
            location TEXT,
            image TEXT,
            status TEXT DEFAULT 'Pending',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    columns = [
        row["name"]
        for row in connection.execute(
            "PRAGMA table_info(complaints)"
        ).fetchall()
    ]

    if "verified" not in columns:
        cursor.execute("""
            ALTER TABLE complaints
            ADD COLUMN verified INTEGER DEFAULT 0
        """)

    connection.commit()
    connection.close()
