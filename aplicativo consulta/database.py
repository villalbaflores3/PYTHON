import sqlite3
from config import DATABASE


def connect():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    return connection


def init_db():
    with connect() as db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS clientes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL,
                nombre_busqueda TEXT NOT NULL,
                drive_folder_id TEXT NOT NULL UNIQUE,
                actualizado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        db.execute("CREATE INDEX IF NOT EXISTS idx_clientes_busqueda ON clientes(nombre_busqueda)")


def replace_clients(clients):
    with connect() as db:
        for client in clients:
            db.execute(
                """
                INSERT INTO clientes (nombre, nombre_busqueda, drive_folder_id, actualizado_en)
                VALUES (?, lower(?), ?, CURRENT_TIMESTAMP)
                ON CONFLICT(drive_folder_id) DO UPDATE SET
                    nombre=excluded.nombre,
                    nombre_busqueda=excluded.nombre_busqueda,
                    actualizado_en=CURRENT_TIMESTAMP
                """,
                (client["name"], client["name"], client["id"]),
            )


def search_clients(query, limit=30):
    normalized = query.strip().lower()
    with connect() as db:
        return db.execute(
            """
            SELECT id, nombre, drive_folder_id, actualizado_en
            FROM clientes
            WHERE nombre_busqueda LIKE ?
            ORDER BY nombre_busqueda
            LIMIT ?
            """,
            (f"%{normalized}%", limit),
        ).fetchall()


def get_client(client_id):
    with connect() as db:
        return db.execute(
            "SELECT id, nombre, drive_folder_id FROM clientes WHERE id = ?", (client_id,)
        ).fetchone()

