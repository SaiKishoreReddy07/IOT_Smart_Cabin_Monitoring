import sqlite3
from datetime import datetime
from werkzeug.security import generate_password_hash

DB_NAME = "cabin_safety.db"


def get_connection():
    return sqlite3.connect(DB_NAME)


def initialize_database():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            password_hash TEXT,
            role TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS sensor_readings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            temperature REAL,
            humidity REAL,
            motion INTEGER,
            mq135 INTEGER,
            mq_gas INTEGER,
            mode TEXT,
            safety_status TEXT,
            air_quality_status TEXT,
            gas_status TEXT,
            timestamp TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS event_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_type TEXT,
            message TEXT,
            severity TEXT,
            mode TEXT,
            timestamp TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            mode TEXT,
            safe_temp REAL,
            warning_temp REAL,
            danger_temp REAL,
            mq135_warning INTEGER,
            mq135_danger INTEGER,
            gas_warning INTEGER,
            gas_danger INTEGER
        )
    """)

    cursor.execute("""
        INSERT OR IGNORE INTO settings (
            id, mode, safe_temp, warning_temp, danger_temp,
            mq135_warning, mq135_danger, gas_warning, gas_danger
        )
        VALUES (1, 'parking', 30, 35, 40, 1200, 2000, 1200, 2000)
    """)

    create_default_user(cursor, "admin", "admin123", "admin")
    create_default_user(cursor, "user", "user123", "user")

    conn.commit()
    conn.close()


def create_default_user(cursor, username, password, role):
    cursor.execute("SELECT id FROM users WHERE username = ?", (username,))
    if cursor.fetchone() is None:
        cursor.execute("""
            INSERT INTO users (username, password_hash, role)
            VALUES (?, ?, ?)
        """, (username, generate_password_hash(password), role))


def get_user_by_username(username):
    conn = get_connection()
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM users WHERE username = ?", (username,))
    row = cursor.fetchone()

    conn.close()
    return dict(row) if row else None


def get_settings():
    conn = get_connection()
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM settings WHERE id = 1")
    settings = dict(cursor.fetchone())

    conn.close()
    return settings


def update_settings(data):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE settings
        SET mode = ?,
            safe_temp = ?,
            warning_temp = ?,
            danger_temp = ?,
            mq135_warning = ?,
            mq135_danger = ?
        WHERE id = 1
    """, (
        data["mode"],
        data["safe_temp"],
        data["warning_temp"],
        data["danger_temp"],
        data["mq135_warning"],
        data["mq135_danger"]
    ))

    conn.commit()
    conn.close()


def insert_sensor_reading(reading):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO sensor_readings (
            temperature, humidity, motion, mq135, mq_gas,
            mode, safety_status, air_quality_status, gas_status, timestamp
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        reading["temperature"],
        reading["humidity"],
        reading["motion"],
        reading["mq135"],
        reading["mq_gas"],
        reading["mode"],
        reading["safety_status"],
        reading["air_quality_status"],
        reading["gas_status"],
        reading["timestamp"]
    ))

    conn.commit()
    conn.close()


def insert_event(event_type, message, severity, mode):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO event_logs (event_type, message, severity, mode, timestamp)
        VALUES (?, ?, ?, ?, ?)
    """, (
        event_type,
        message,
        severity,
        mode,
        datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ))

    conn.commit()
    conn.close()


def get_latest_reading():
    conn = get_connection()
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM sensor_readings ORDER BY id DESC LIMIT 1")
    row = cursor.fetchone()

    conn.close()
    return dict(row) if row else None


def get_recent_readings(limit=30):
    conn = get_connection()
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM sensor_readings ORDER BY id DESC LIMIT ?", (limit,))
    rows = [dict(row) for row in cursor.fetchall()]

    conn.close()
    return list(reversed(rows))


def get_recent_events(limit=30):
    conn = get_connection()
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM event_logs ORDER BY id DESC LIMIT ?", (limit,))
    rows = [dict(row) for row in cursor.fetchall()]

    conn.close()
    return rows


def get_all_readings(limit=100):
    conn = get_connection()
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM sensor_readings ORDER BY id DESC LIMIT ?", (limit,))
    rows = [dict(row) for row in cursor.fetchall()]

    conn.close()
    return rows