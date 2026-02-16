### @@@ ESTE ARCHIVO ASUME QUE TU SCHEMA ES EL MISMO QUE ESTÁ EN README.MD @@@

import sqlite3
from datetime import date, datetime
from pathlib import Path
from dotenv import load_dotenv
import os

load_dotenv()
DB_PATH = os.getenv("DB_PATH")

def get_db():
    conn = sqlite3.connect(DB_PATH) # Cambiá acá si tu database no es bot.db y/o no está ubicada en bot/
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def get_daily_count(instructor_id: int, fecha: str = None):
    fecha = fecha or str(date.today())
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT count AS count FROM daily_counts WHERE instructor_id = ? AND date = ?", (instructor_id, fecha))
        result = cursor.fetchone()
        return result[0] if result else 0
    
def set_daily_count(instructor_id: int, count: int, fecha: str = None):
    fecha = fecha or str(date.today())
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT count FROM daily_counts WHERE instructor_id = ? AND date = ?", (instructor_id, fecha))
        if cursor.fetchone():
            cursor.execute("UPDATE daily_counts SET count = ?, edited = 1 WHERE instructor_id = ? AND date = ?", (count, instructor_id, fecha))
        else:
            cursor.execute("INSERT INTO daily_counts (instructor_id, date, count, edited) VALUES (?, ?, ?, 1)", (instructor_id, fecha, count))

def oral_pass(user_id: int, instructor_id: int, fecha: str = None):
    fecha = fecha or str(date.today())
    with get_db() as conn:
        cursor = conn.cursor()
        try:
            # ---------------------------
            # 1️⃣ Comprobar semana actual y que el usuario no haya rendido
            # ---------------------------
            if already_sat_this_week(user_id, fecha):
                raise ValueError("No se puede aprobar: el usuario ya rindió en estas oposiciones.")

            row = cursor.execute("SELECT id FROM weeks WHERE current = 1").fetchone()
            currentweekid = row[0] if row else None
            if currentweekid is None:
                raise ValueError("No hay semana actual definida en weeks")

            # ---------------------------
            # 2️⃣ Insertar submission y passed
            # ---------------------------
            cursor.execute(
                "INSERT INTO submissions (user_id, instructor_id, date, week_id) VALUES (?, ?, ?, ?)",
                (user_id, instructor_id, fecha, currentweekid)
            )
            submission_id = cursor.lastrowid
            cursor.execute(
                "INSERT INTO passed (submission_id) VALUES (?)",
                (submission_id,)
            )

            # ---------------------------
            # 3️⃣ Actualizar daily count
            # ---------------------------
            cursor.execute(
                "SELECT count FROM daily_counts WHERE instructor_id = ? AND date = ?",
                (instructor_id, fecha)
            )
            result = cursor.fetchone()
            nueva_cantidad = (result[0] if result else 0) + 1

            if result:
                cursor.execute(
                    "UPDATE daily_counts SET count = ?, edited = 1 WHERE instructor_id = ? AND date = ?",
                    (nueva_cantidad, instructor_id, fecha)
                )
            else:
                cursor.execute(
                    "INSERT INTO daily_counts (instructor_id, date, count, edited) VALUES (?, ?, ?, 1)",
                    (instructor_id, fecha, nueva_cantidad)
                )

            conn.commit()  # todo salió bien, confirmamos cambios

        except Exception as e:
            conn.rollback()  # falla algo, se deshace todo
            raise e

def oral_fail(user_id: int, instructor_id: int, fecha: str = None, note: str = None):
    fecha = fecha or str(date.today())
    with get_db() as conn:
        cursor = conn.cursor()
        try:
            # ---------------------------
            # 1️⃣ Comprobar semana actual y que el usuario no haya rendido
            # ---------------------------
            if already_sat_this_week(user_id, fecha):
                raise ValueError("No se puede desaprobar: el usuario ya rindió en estas oposiciones.")

            row = cursor.execute("SELECT id FROM weeks WHERE current = 1").fetchone()
            currentweekid = row[0] if row else None
            if currentweekid is None:
                raise ValueError("No hay semana actual definida en weeks")

            # ---------------------------
            # 2️⃣ Insertar submission y failed
            # ---------------------------
            cursor.execute(
                "INSERT INTO submissions (user_id, instructor_id, date, week_id) VALUES (?, ?, ?, ?)",
                (user_id, instructor_id, fecha, currentweekid)
            )
            submission_id = cursor.lastrowid
            cursor.execute(
                "INSERT INTO failed (submission_id, note) VALUES (?, ?)",
                (submission_id, note)
            )

            # ---------------------------
            # 3️⃣ Actualizar daily count
            # ---------------------------
            cursor.execute(
                "SELECT count FROM daily_counts WHERE instructor_id = ? AND date = ?",
                (instructor_id, fecha)
            )
            result = cursor.fetchone()
            nueva_cantidad = (result[0] if result else 0) + 1

            if result:
                cursor.execute(
                    "UPDATE daily_counts SET count = ?, edited = 1 WHERE instructor_id = ? AND date = ?",
                    (nueva_cantidad, instructor_id, fecha)
                )
            else:
                cursor.execute(
                    "INSERT INTO daily_counts (instructor_id, date, count, edited) VALUES (?, ?, ?, 1)",
                    (instructor_id, fecha, nueva_cantidad)
                )

            conn.commit()  # todo salió bien, confirmamos cambios

        except Exception as e:
            conn.rollback()  # falla algo, se deshace todo
            raise e
def get_week_by_date(fecha):
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM weeks WHERE date = ?", (fecha,))
        row = cursor.fetchone()
        return row[0]
    
def add_oral(instructor_id: int, fecha):  
    # Sumar 1 oral corregido para el instructor
    fecha_str = str(fecha)
    current_count = get_daily_count(instructor_id, fecha_str)
    set_daily_count(instructor_id, current_count + 1, fecha_str)

def already_sat_this_week_set(user_id: int, fecha, flag: bool):

    flag_int = int(flag)

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        INSERT INTO sat_this_week (user_id, sat)
        VALUES (?, ?)
        ON CONFLICT(user_id) DO UPDATE SET sat=excluded.sat
        """, (user_id, flag_int))

def already_sat_this_week(user_id: int, fecha) -> bool:

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT sat FROM sat_this_week WHERE user_id = ?", (user_id,))
        row = cursor.fetchone()
        if not row:
            return False
        return bool(row[0])

def set_current_week(start: str, end: str):
    """
    Setea una nueva semana en la tabla weeks.
    start, end: strings en formato 'YYYY-MM-DD'
    """
    from bot.db import get_db

    start_date = datetime.strptime(start, "%Y-%m-%d").date()
    end_date = datetime.strptime(end, "%Y-%m-%d").date()

    # Calculamos los 7 días de la semana incluyendo start y end
    total_days = (end_date - start_date).days + 1
    if total_days != 7:
        raise ValueError("La semana debe tener exactamente 7 días.")

    with get_db() as conn:
        cursor = conn.cursor()

        # Verificar si alguna semana existente se superpone
        cursor.execute("SELECT id, date_start, date_end FROM weeks")
        for row in cursor.fetchall():
            existing_start = datetime.strptime(row["date_start"], "%Y-%m-%d").date()
            existing_end = datetime.strptime(row["date_end"], "%Y-%m-%d").date()
            # Si hay superposición
            if not (end_date < existing_start or start_date > existing_end):
                raise ValueError(f"La nueva semana se superpone con la semana existente {row['id']}")

        # Desactivar semana actual y reiniciar gente que rindió
        cursor.execute("UPDATE weeks SET current = 0 WHERE current = 1")
        cursor.execute("UPDATE sat_this_week SET sat = 0 WHERE sat = 1")

        # Insertar la nueva semana
        cursor.execute(
            "INSERT INTO weeks (date_start, date_end, current) VALUES (?, ?, 1)",
            (str(start_date), str(end_date))
        )