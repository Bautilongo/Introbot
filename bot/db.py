import mysql.connector
from datetime import date

def get_connection():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="",        # o tu contraseña si tenés
        database="bot"      # nombre de tu base en phpMyAdmin
    )

def get_orales(user_id: int, fecha: str = None):
    fecha = fecha or str(date.today())
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT count FROM oral_submissions WHERE user_id = %s AND date = %s", (user_id, fecha))
        result = cursor.fetchone()
        return result[0] if result else 0
    finally:
        cursor.close()
        conn.close()

def set_orales(user_id: int, count: int, fecha: str = None):
    fecha = fecha or str(date.today())
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT id FROM oral_submissions WHERE user_id = %s AND date = %s", (user_id, fecha))
        if cursor.fetchone():
            cursor.execute("UPDATE oral_submissions SET count = %s WHERE user_id = %s AND date = %s", (count, user_id, fecha))
        else:
            cursor.execute("INSERT INTO oral_submissions (user_id, date, count) VALUES (%s, %s, %s)", (user_id, fecha, count))
        conn.commit()
    finally:
        cursor.close()
        conn.close()

def aprobar_oral(user_id: int, instructor_id: int, fecha):
    if ya_desaprobo_esta_oposicion(user_id, fecha):
        raise ValueError("No se puede aprobar: el usuario ya desaprobó en estas oposiciones.")

    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO passed (user_id, instructor_id, date) VALUES (%s, %s, %s)",
            (user_id, instructor_id, fecha)
        )
        conn.commit()
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        cursor.close()
        conn.close()

def desaprobar_oral(user_id: int, instructor_id: int, fecha, note: str = None):
    print("LLAMADO A desaprobar_oral")  # DEBUG
    start_date, end_date = get_oposicion_range(fecha)
    if start_date and end_date:
        conn = get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                "SELECT 1 FROM passed WHERE user_id = %s AND date BETWEEN %s AND %s LIMIT 1",
                (user_id, start_date, end_date)
            )
            if cursor.fetchone():
                raise ValueError("No se puede desaprobar: el usuario ya está aprobado en estas oposiciones.")
        finally:
            cursor.close()
            conn.close()

    # Registrar la desaprobación
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO failed (user_id, instructor_id, date, note) VALUES (%s, %s, %s, %s)",
            (user_id, instructor_id, fecha, note.strip() if note else None)
        )
        conn.commit()
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        cursor.close()
        conn.close()

    # Sumar 1 oral corregido para el instructor
    fecha_str = str(fecha)
    current_count = get_orales(instructor_id, fecha_str)
    set_orales(instructor_id, current_count + 1, fecha_str)

def get_oposicion(fecha):
    day = fecha.day
    if 1 <= day <= 7:
        return 1
    elif 12 <= day <= 19:
        return 2
    elif 24 <= day <= 28:
        return 3
    return None

def get_oposicion_range(fecha):
    oposicion = get_oposicion(fecha)
    year = fecha.year
    month = fecha.month
    if oposicion == 1:
        return date(year, month, 1), date(year, month, 7)
    elif oposicion == 2:
        return date(year, month, 12), date(year, month, 19)
    elif oposicion == 3:
        return date(year, month, 24), date(year, month, 28)
    return None, None

def ya_desaprobo_esta_oposicion(user_id: int, fecha) -> bool:
    start_date, end_date = get_oposicion_range(fecha)
    if not start_date or not end_date:
        return False
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "SELECT 1 FROM failed WHERE user_id = %s AND date BETWEEN %s AND %s LIMIT 1",
            (user_id, start_date, end_date)
        )
        result = cursor.fetchone()
        return result is not None
    finally:
        cursor.close()
        conn.close()
