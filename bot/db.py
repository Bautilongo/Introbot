### @@@                                                                    @@@
### @@@ ESTE ARCHIVO ASUME QUE TU SCHEMA ES EL MISMO QUE ESTÁ EN README.MD @@@
### @@@                                                                    @@@

import sqlite3
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
from dotenv import load_dotenv
from pathlib import Path
import os

load_dotenv()
DB_PATH = Path(os.getenv("DB_PATH")).resolve()
INTRO_PANNEL_CHANNEL_ID = int(os.getenv("INTRO_PANEL_CHANNEL_ID"))

argentina_tz = ZoneInfo("America/Argentina/Buenos_Aires")

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def get_daily_count(instructor_id: int, fecha: date) -> int:
    fecha = fecha.isoformat()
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

def oral_pass(user_id: int, instructor_id: int):
    now = datetime.now(argentina_tz)
    with get_db() as conn:
        cursor = conn.cursor()
        try:
            # ---------------------------
            # 1️⃣ Comprobar semana actual y que el usuario no haya rendido
            # ---------------------------
            row = cursor.execute("SELECT id FROM weeks WHERE date_start <= ? AND date_end >= ?", (datetime.now(argentina_tz).date(), datetime.now(argentina_tz).date())).fetchone()
            currentweekid = row[0] if row else None
            if currentweekid is None:
                raise ValueError("No hay semana actual definida en weeks")

            # ---------------------------
            # 2️⃣ Insertar submission y passed
            # ---------------------------
            cursor.execute(
                "INSERT INTO submissions (user_id, instructor_id, datetime, week_id) VALUES (?, ?, ?, ?)",
                (user_id, instructor_id, now.isoformat(), currentweekid)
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
                (instructor_id, now.date().isoformat())
            )
            result = cursor.fetchone()
            nueva_cantidad = (result[0] if result else 0) + 1

            if result:
                cursor.execute(
                    "UPDATE daily_counts SET count = ?, edited = 0 WHERE instructor_id = ? AND date = ?",
                    (nueva_cantidad, instructor_id, now.date().isoformat())
                )
            else:
                cursor.execute(
                    "INSERT INTO daily_counts (instructor_id, date, count, edited) VALUES (?, ?, ?, 1)",
                    (instructor_id, now.date().isoformat(), nueva_cantidad)
                )

        except Exception as e:
            raise e

def oral_fail(user_id: int, instructor_id: int, fecha: str = None, note: str = None):
    now = datetime.now(argentina_tz)
    with get_db() as conn:
        cursor = conn.cursor()
        try:
            # ---------------------------
            # 1️⃣ Comprobar semana actual y que el usuario no haya rendido
            # ---------------------------
            row = cursor.execute("SELECT id FROM weeks WHERE date_start <= ? AND date_end >= ?", (datetime.now(argentina_tz).date(), datetime.now(argentina_tz).date())).fetchone()
            currentweekid = row[0] if row else None
            if currentweekid is None:
                raise ValueError("No hay semana actual definida en weeks")

            # ---------------------------
            # 2️⃣ Insertar submission y failed
            # ---------------------------
            cursor.execute(
                "INSERT INTO submissions (user_id, instructor_id, datetime, week_id) VALUES (?, ?, ?, ?)",
                (user_id, instructor_id, now.isoformat(), currentweekid)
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
                (instructor_id, now.date().isoformat())
            )
            result = cursor.fetchone()
            nueva_cantidad = (result[0] if result else 0) + 1

            if result:
                cursor.execute(
                    "UPDATE daily_counts SET count = ?, edited = 0 WHERE instructor_id = ? AND date = ?",
                    (nueva_cantidad, instructor_id, now.date().isoformat())
                )
            else:
                cursor.execute(
                    "INSERT INTO daily_counts (instructor_id, date, count, edited) VALUES (?, ?, ?, 1)",
                    (instructor_id, now.date().isoformat(), nueva_cantidad)
                )

            conn.commit()  # todo salió bien, confirmamos cambios

        except Exception as e:
            conn.rollback()  # falla algo, se deshace todo
            raise e
        
def get_week_by_date(date_: date):

    date_str = date_.isoformat()

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        SELECT 
            date_start,
            date_end,
            kind,
            id,
            CASE WHEN ? = date_start THEN 1 ELSE 0 END AS is_first_day,
            CASE WHEN ? = date_end   THEN 1 ELSE 0 END AS is_last_day
        FROM weeks
        WHERE date_start <= ?
        AND date_end >= ?
        LIMIT 1
        """, (date_str, date_str, date_str, date_str))

        row = cursor.fetchone()
        return row if row else None
        
def get_last_week():
    """Devuelve la última semana a hoy que no haya sido finalizada"""

    date_ = datetime.now(argentina_tz).date()
    date_str = date_.isoformat()

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        SELECT 
            date_start,
            date_end,
            kind,
            id,
            CASE WHEN ? = date_start THEN 1 ELSE 0 END AS is_first_day,
            CASE WHEN ? = date_end   THEN 1 ELSE 0 END AS is_last_day
        FROM weeks
        WHERE ended = 0
        AND date_end >= ?
        AND date_end < ?
        ORDER BY date_end DESC
        LIMIT 1
        """, (date_str, date_str, (date_ - timedelta(days=2)).isoformat(), date_str))

        row = cursor.fetchone()
        return row if row else None

def get_current_week():
    """
    Devuelve la semana actual, si se está en una
    """

    date_ = datetime.now(argentina_tz).date()

    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        SELECT *
        FROM weeks
        WHERE date_start <= ?
        AND date_end >= ?
        """, (date_.isoformat(), date_.isoformat()))

        row = cursor.fetchone()

        return row if row else None
    

def add_oral(instructor_id: int, fecha):  
    # Sumar 1 oral corregido para el instructor
    fecha_str = str(fecha)
    current_count = get_daily_count(instructor_id, date.fromisoformat(fecha_str))
    set_daily_count(instructor_id, current_count + 1, fecha_str)

def create_new_week(start_date: date, end_date: date, message_id: int, kind: int):
    """
    Setea una nueva semana en la tabla weeks.
    start, end: strings en formato 'YYYY-MM-DD'
    """

    if end_date < start_date:
        raise ValueError("La fecha de fin no puede ser anterior a la de inicio")
    
    # if start_date < datetime.now(argentina_tz).date():
    #     raise ValueError("La fecha de inicio no puede ser anterior a la fecha de hoy")

    with get_db() as conn:
        cursor = conn.cursor()

        # Insertar la nueva semana
        cursor.execute(
            "INSERT INTO weeks (date_start, date_end, kind, message_id) VALUES (?, ?, ?, ?)",
            (start_date.isoformat(), end_date.isoformat(), kind, message_id) # .isoformat() devuelve lo mismo que str() pero de manera más clara
        )

        week_id = cursor.lastrowid
        current_day = start_date

        # Insertar nuevos días de introducciones
        while current_day <= end_date:
            cursor.execute(
                "INSERT INTO week_introductions (week_id, date, instructor_id, hour) VALUES (?, ?, NULL, NULL)",
                (week_id, current_day)
            )
            current_day = current_day + timedelta(days=1)

def register_instructor(instructor_id, minimum, username):
    with get_db() as conn:
        cursor = conn.cursor()
        try:
            cursor.execute(
                "SELECT 1 FROM instructors WHERE id = ?", (instructor_id,)
            )

            exists = cursor.fetchone() is not None

            cursor.execute("""
            INSERT INTO instructors (id, minimum, username)
            VALUES (?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
            minimum = excluded.minimum
            """, (instructor_id, minimum, username))

            if exists:
                return 1
            else:
                return 0
        except Exception as e:
            raise ValueError(str(e))
        
def unregister_instructor(instructor_id):
    with get_db() as conn:
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT 1 FROM instructors WHERE id = ?", (instructor_id,))
            exists = cursor.fetchone() is not None

            cursor.execute("DELETE FROM instructors WHERE id = ?", (instructor_id,))
            if exists:
                return 1
            else:
                return 0
        except Exception as e:
            raise ValueError(str(e))

def get_count(instructor_id, date) -> int:
    try:
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT count FROM daily_counts WHERE instructor_id = ? AND date = ?", (instructor_id, date))
            row = cursor.fetchone()
            return row["count"] if row is not None else 0
    except Exception as e:
        print(e)

def isinstructor(instructor_id) -> bool:
    with get_db() as conn:
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT id FROM instructors WHERE id = ?", (instructor_id,))
            row = cursor.fetchone()
            if row is not None:
                return True
            else: 
                return False
        except Exception as e:
            print(e)

def get_minimum(instructor_id) -> int:
    with get_db() as conn:
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT minimum FROM instructors WHERE id = ?", (instructor_id,))
            row = cursor.fetchone()[0]
            return row
        except Exception as e:
            print(e)

def get_week_by_date(target_date: str) -> int | None:
    with get_db() as conn:
        cursor = conn.cursor()

        cursor.execute("SELECT id FROM weeks WHERE date_start <= ? AND date_end >= ?", (target_date, target_date))

        row = cursor.fetchone()
        return row["id"] if row else None

def get_occupied_days() -> list[str] | None: # IMPORTANTE, DEBE DEVOLVER NONE SOLAMENTE CUANDO NO HAY WEEK EN LA DATABASE PARA NO ROMPER LOS EVENTOS
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM weeks WHERE date_start <= ? AND date_end >= ?", (datetime.now(argentina_tz).date(), datetime.now(argentina_tz).date()))
        week = cursor.fetchone()
        if not week:
            return None
        cursor.execute(
            """
            SELECT date, instructor_id, helper_id, id, hour, done, announced
            FROM week_introductions
            WHERE week_id = ?
            AND instructor_id IS NOT NULL
            """,
            (week["id"],)
        )
        rows = cursor.fetchall()
        return rows

def day_claim(instructor_id, hour, day: str) -> int | None:
    with get_db() as conn:
        cursor = conn.cursor()

        cursor.execute("""
            UPDATE week_introductions
            SET instructor_id = ?, hour = ?
            WHERE date = ? AND instructor_id IS NULL
        """, (instructor_id, hour, day))
        conn.commit()

        if cursor.rowcount == 0:
            # Nadie pudo reclamar porque ya estaba ocupado
            return None
        else:
            # Claim hecho exitosamente
            cursor.execute("SELECT id FROM week_introductions WHERE date = ?", (day,))
            return cursor.fetchone()["id"]            

def day_unclaim(instructor_id, claim_id):
    with get_db() as conn:
        try:
            cursor = conn.cursor()
            # Obtener message_id del anuncio antes de resetear
            cursor.execute("SELECT message_id FROM week_introductions WHERE id = ? AND instructor_id = ?", (claim_id, instructor_id))
            row = cursor.fetchone()
            if not row:
                return None  # no existe o no pertenece a este instructor
            announce_message_id = row["message_id"]

            # Limpiar asistencias registradas para esta intro
            cursor.execute("DELETE FROM attendance WHERE intro_id = ?", (claim_id,))

            # Resetear el día
            cursor.execute("UPDATE week_introductions SET instructor_id = NULL, helper_id = NULL, hour = NULL, done = 0, announced = 0, message_id = NULL WHERE id = ? AND instructor_id = ?", (claim_id, instructor_id))
            conn.commit()
            if cursor.rowcount == 0:
                return None
            return announce_message_id  # puede ser None si nunca se anunció
        except Exception as e:
            print(e)
            return None

def day_claim_helper(user_id, claim_id):
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE week_introductions SET helper_id = ? WHERE id = ? AND helper_id IS NULL", (user_id, claim_id))
        conn.commit()
        return cursor.rowcount > 0

def day_unclaim_helper(user_id, claim_id):
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE week_introductions SET helper_id = NULL WHERE id = ? AND helper_id = ?", (claim_id, user_id))
        conn.commit()
        return cursor.rowcount > 0

def get_users():
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id FROM users
            UNION
            SELECT user_id AS id FROM submissions
            UNION 
            SELECT id FROM instructors
            """
        )
        rows = cursor.fetchall()
        return rows

def update_users(users: list[dict]):
    with get_db() as conn:
        cursor = conn.cursor()

        data = [
            (u["id"], u["username"], u["avatar"])
            for u in users
        ]
        try:
            cursor.executemany("""
                INSERT INTO users (id, username, avatar)
                VALUES (?, ?, ?)
                ON CONFLICT(id)
                DO UPDATE SET
                    username = excluded.username,
                    avatar = excluded.avatar
            """, data)
        except Exception as e:
            print("No se pudo updatear la tabla de usuarios:", str(e))

def update_instructors():
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE instructors
            SET username = (
                SELECT username
                FROM users
                WHERE users.id = instructors.id
            )
            WHERE id IN (SELECT id FROM users)
        """)

def toggle_attendance(user_id, intro_id) -> bool: # Devuelve True si se eliminó, False si se insertó
    with get_db() as conn:
        cursor = conn.cursor()

        # Check if the intro is already done
        cursor.execute("SELECT done FROM week_introductions WHERE id = ?", (intro_id,))
        row = cursor.fetchone()
        if row and row["done"] == 1:
            raise ValueError("No se puede cambiar la asistencia de una intro que ya finalizó.")

        cursor.execute("""
            DELETE FROM attendance
            WHERE user_id = ? AND intro_id = ?
        """, (user_id, intro_id))

        if cursor.rowcount == 1:
            return True  # estaba confirmado, ahora se removió

        cursor.execute("""
            INSERT INTO attendance (user_id, intro_id)
            VALUES (?, ?)
        """, (user_id, intro_id))

        return False  # ahora se confirmó
    
def mark_today_intro_done():
    today = datetime.now(argentina_tz).date().isoformat()
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE week_introductions SET done = 1 WHERE date = ?", (today,))
        conn.commit()

def get_today_intro():
    today = datetime.now(argentina_tz).date().isoformat()
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id, instructor_id, helper_id, hour, done, message_id FROM week_introductions WHERE date = ?", (today,))
        row = cursor.fetchone()
        return dict(row) if row else None
    
def overlaps_week(start_date: date, end_date: date):
    with get_db() as conn:
        cursor = conn.cursor()
        # Verificar si alguna semana existente se superpone
        cursor.execute("SELECT id, date_start, date_end FROM weeks")
        for row in cursor.fetchall():
            existing_start = datetime.strptime(row["date_start"], "%Y-%m-%d").date()
            existing_end = datetime.strptime(row["date_end"], "%Y-%m-%d").date()
            # Si hay superposición
            if not (end_date < existing_start or start_date > existing_end):
                return True
        return False

def get_instructors_week(week):
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        SELECT
            i.id,
            i.username,
            i.minimum,
            d.date,
            d.count,
            d.edited
        FROM instructors i
        LEFT JOIN daily_counts d
            ON d.instructor_id = i.id
            AND d.date >= ?
            AND d.date <= ?
        """, (week["date_start"], week["date_end"]))

        rows = cursor.fetchall()

    result = {}

    for row in rows:
        iid = row["id"]

        if iid not in result:
            result[iid] = {
                "instructor": {
                    "id": row["id"],
                    "username": row["username"],
                    "minimum": row["minimum"],
                },
                "counts": []
            }

        if row["date"] is not None:
            result[iid]["counts"].append({
                "date": row["date"],
                "count": row["count"],
                "edited": row["edited"]
            })

    return list(result.values())

def get_all_instructors():
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id, username FROM instructors")
        return [dict(row) for row in cursor.fetchall()]

def get_weekly_instructor_totals(fecha: date):
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id, date_start, date_end FROM weeks WHERE date_start <= ? AND date_end >= ?", (fecha.isoformat(), fecha.isoformat()))
        week = cursor.fetchone()
        
        if not week:
            return []
            
        cursor.execute("""
        SELECT
            i.id,
            i.username,
            u.avatar,
            COALESCE(SUM(d.count), 0) as total_count
        FROM instructors i
        LEFT JOIN users u ON i.id = u.id
        LEFT JOIN daily_counts d
            ON d.instructor_id = i.id
            AND d.date >= ?
            AND d.date <= ?
        GROUP BY i.id
        ORDER BY total_count DESC
        """, (week["date_start"], week["date_end"]))
        
        return [dict(row) for row in cursor.fetchall()]

def get_instructor_weekly_counts_filled(instructor_id: int, fecha: date):
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id, date_start, date_end FROM weeks WHERE date_start <= ? AND date_end >= ?", (fecha.isoformat(), fecha.isoformat()))
        week = cursor.fetchone()
        
        if not week:
            return []
            
        start_date = date.fromisoformat(week["date_start"])
        end_date = date.fromisoformat(week["date_end"])
        
        # Bring the actual counts
        cursor.execute("""
        SELECT date, count, edited FROM daily_counts
        WHERE instructor_id = ? AND date >= ? AND date <= ?
        """, (instructor_id, week["date_start"], week["date_end"]))
        
        counts_dict = {row["date"]: dict(row) for row in cursor.fetchall()}
        
        result = []
        current_day = start_date
        while current_day <= end_date:
            day_str = current_day.isoformat()
            display_str = current_day.strftime("%d/%m")
            
            if day_str in counts_dict:
                row_copy = dict(counts_dict[day_str])
                row_copy["display_date"] = display_str
                result.append(row_copy)
            else:
                result.append({
                    "date": day_str,
                    "display_date": display_str,
                    "count": 0,
                    "edited": 0
                })
            current_day += timedelta(days=1)
            
        return result

def end_week(week: int):
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE weeks SET ended = 1 WHERE id = ?", (week,))

def get_all_weeks_summary():
    """Devuelve todas las semanas con totales por instructor e intros."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id, date_start, date_end, kind, ended FROM weeks ORDER BY date_start DESC")
        weeks = [dict(row) for row in cursor.fetchall()]

        for week in weeks:
            cursor.execute("""
            SELECT
                i.id,
                i.username,
                i.minimum,
                u.avatar,
                COALESCE(SUM(d.count), 0) as total_count
            FROM instructors i
            LEFT JOIN users u ON i.id = u.id
            LEFT JOIN daily_counts d
                ON d.instructor_id = i.id
                AND d.date >= ?
                AND d.date <= ?
            GROUP BY i.id
            ORDER BY total_count DESC
            """, (week["date_start"], week["date_end"]))
            week["instructors"] = [dict(row) for row in cursor.fetchall()]

            cursor.execute("""
            SELECT wi.id, wi.date, wi.hour, wi.done, wi.instructor_id,
                   u.username as instructor_name
            FROM week_introductions wi
            LEFT JOIN users u ON wi.instructor_id = u.id
            WHERE wi.week_id = ?
            AND wi.instructor_id IS NOT NULL
            ORDER BY wi.date ASC
            """, (week["id"],))
            week["intros"] = [dict(row) for row in cursor.fetchall()]

        return weeks

def get_intro_attendees(intro_id: int) -> list:
    """Devuelve la lista de user_id que confirmaron asistencia a una intro."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT user_id FROM attendance WHERE intro_id = ?", (intro_id,))
        return [row["user_id"] for row in cursor.fetchall()]

def get_intro_detail(intro_id: int):
    """Devuelve el detalle de una intro (info + asistentes con username/avatar)."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT wi.id, wi.date, wi.hour, wi.done,
                   wi.instructor_id, wi.helper_id,
                   u_inst.username AS instructor_name,
                   u_inst.avatar   AS instructor_avatar,
                   u_help.username AS helper_name,
                   u_help.avatar   AS helper_avatar
            FROM week_introductions wi
            LEFT JOIN users u_inst ON u_inst.id = wi.instructor_id
            LEFT JOIN users u_help ON u_help.id = wi.helper_id
            WHERE wi.id = ?
        """, (intro_id,))
        row = cursor.fetchone()
        if not row:
            return None
        intro = dict(row)

        cursor.execute("""
            SELECT a.user_id, u.username, u.avatar
            FROM attendance a
            LEFT JOIN users u ON u.id = a.user_id
            WHERE a.intro_id = ?
            ORDER BY u.username
        """, (intro_id,))
        intro["attendees"] = [dict(r) for r in cursor.fetchall()]
        return intro

def set_intro_attendees(intro_id: int, user_ids: list):
    """Reemplaza la attendance de una intro con la lista de user_ids dada."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM attendance WHERE intro_id = ?", (intro_id,))
        for uid in user_ids:
            cursor.execute(
                "INSERT INTO attendance (intro_id, user_id) VALUES (?, ?)",
                (intro_id, uid)
            )

def get_user_intros(user_id: int) -> list:
    """Devuelve todas las intros a las que asistió el usuario, con info del instructor."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT wi.id, wi.date, wi.hour, wi.done,
                   wi.instructor_id,
                   u_inst.username AS instructor_name,
                   u_inst.avatar   AS instructor_avatar
            FROM attendance a
            JOIN week_introductions wi ON wi.id = a.intro_id
            LEFT JOIN users u_inst ON u_inst.id = wi.instructor_id
            WHERE a.user_id = ?
            ORDER BY wi.date DESC
        """, (user_id,))
        return [dict(row) for row in cursor.fetchall()]

def get_instructors() -> list:
    """Devuelve todos los instructores con su username y mínimo."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id, username, minimum FROM instructors ORDER BY username")
        return [dict(row) for row in cursor.fetchall()]

def blacklist(user_id: int, blame: int, reason: str|None = None):
    """Agrega/remueve un usuario de la blacklist"""
    try:
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("INSERT INTO blacklist (user_id, date, blame, reason) VALUES (?, ?, ?, ?)", (user_id, datetime.now(argentina_tz).strftime("%Y-%m-%d"), blame, reason))
    except Exception as e:
        if "UNIQUE constraint failed" in str(e):
            raise ValueError("Este usuario ya está blacklisteado!")
        else: 
            raise ValueError(f"Error al modificar la blacklist: {str(e)}")

def unblacklist(user_id: int):
    """Remueve un usuario de la blacklist"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM blacklist WHERE user_id = ?", (user_id,))
        if cursor.rowcount == 0:
            raise ValueError("Este usuario no estaba en la blacklist!")

def is_blacklisted(user_id: int) -> dict | None:
    """Verifica si un usuario está en la blacklist"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT blame, reason, date FROM blacklist WHERE user_id = ?", (user_id,))
        row = cursor.fetchone()
        return row if row else None

def get_blacklisted_users() -> list[dict]:
    """Devuelve todos los usuarios blacklisteados con info de quién los blaqueó y la razón"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT b.user_id, b.date, b.blame, b.reason, u.username
            FROM blacklist b
            LEFT JOIN users u ON u.id = b.user_id 
            ORDER BY date DESC
        """)
        return [dict(row) for row in cursor.fetchall()]