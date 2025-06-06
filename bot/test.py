from db import get_connection

def test_connection():
    try:
        conn = get_connection()
        cursor = conn.cursor()

        # Verificamos si puede listar las tablas existentes
        cursor.execute("SHOW TABLES")
        tablas = cursor.fetchall()

        print("✅ Conexión exitosa. Tablas encontradas:")
        for tabla in tablas:
            print(f" - {tabla[0]}")

        cursor.close()
        conn.close()
    except Exception as e:
        print("❌ Error al conectar con la base de datos:", e)

if __name__ == "__main__":
    test_connection()
