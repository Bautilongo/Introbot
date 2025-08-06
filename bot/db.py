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
    conn = get_connection()  # <--- esta función debe estar definida arriba
    cursor = conn.cursor()
    cursor.execute("SELECT count FROM oral_submissions WHERE user_id = %s AND date = %s", (user_id, fecha))
    result = cursor.fetchone()
    cursor.close()
    conn.close()
    return result[0] if result else 0

def set_orales(user_id: int, count: int, fecha: str = None):
    fecha = fecha or str(date.today())
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM oral_submissions WHERE user_id = %s AND date = %s", (user_id, fecha))
    if cursor.fetchone():
        cursor.execute("UPDATE oral_submissions SET count = %s WHERE user_id = %s AND date = %s", (count, user_id, fecha))
    else:
        cursor.execute("INSERT INTO oral_submissions (user_id, date, count) VALUES (%s, %s, %s)", (user_id, fecha, count))
    conn.commit()
    cursor.close()
    conn.close()

def aprobar_oral(user_id: int, instructor_id: int, fecha):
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
