
import os
import sqlite3
import re
import hashlib
import hmac
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "users.db"
STORAGE_DIR = BASE_DIR / "storage"


def init_db():
    connection = sqlite3.connect(DB_PATH)

    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS users (
                username TEXT PRIMARY KEY,
                salt BLOB NOT NULL,
                password_hash BLOB NOT NULL
            )
        """)
        connection.commit()
    finally:
        connection.close()




def hash_password(password, salt):
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

    kdf = Scrypt(
        salt=salt,
        length=32,
        n=2**14,
        r=8,
        p=1
    )

    return kdf.derive(password.encode("utf-8"))



def register_user(username, password):
    if not re.fullmatch(r"[a-z0-9_]{3,30}", username):
        raise ValueError("Invalid username.")

    if not 12 <= len(password) <= 128:
        raise ValueError("Invalid password length.")

    salt = os.urandom(16)
    password_hash = hash_password(password, salt)

    init_db()

    connection = sqlite3.connect(DB_PATH)

    try:
        connection.execute(
            "INSERT INTO users (username, salt, password_hash) VALUES (?, ?, ?)",
            (username, salt, password_hash)
        )
        connection.commit()

    except sqlite3.IntegrityError:
        raise ValueError("Registration failed.") from None

    finally:
        connection.close()



def authenticate_user(username, password):
    if not re.fullmatch(r"[a-z0-9_]{3,30}", username):
        return False

    if not 12 <= len(password) <= 128:
        return False

    init_db()

    connection = sqlite3.connect(DB_PATH)

    try:
        user = connection.execute(
            "SELECT salt, password_hash FROM users WHERE username = ?",
            (username,)
        ).fetchone()
    finally:
        connection.close()

    if user is None:
        return False

    salt, stored_hash = user
    calculated_hash = hash_password(password, salt)

    return hmac.compare_digest(stored_hash, calculated_hash)
