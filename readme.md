# 🤖 BOTV2 - Discord Bot con Registro de Orales y Herramientas de Moderación

Este bot está pensado para servidores educativos o de rol, y permite registrar actividades como correcciones orales, gestionar introducciones, editar mensajes, y obtener Steam Hexes de usuarios.

---

## 📂 Estructura del proyecto

```
bot/
├── commands/ # Comandos slash modularizados (intro, steam, orales, etc.)
├── db.py # Acceso a base de datos MySQL
├── counts.py # Listener para contar orales automáticamente
config.py # TOKEN de Discord (sensible, usar .env recomendado)
main.py # Punto de entrada principal del bot
```


---

## ⚙️ Requisitos

### Python >= 3.9  
(Por uso de `discord.py 2.2.2` con comandos `app_commands`)

### Paquetes:

discord.py==2.2.2
aiohttp
pytz
requests
mysql-connector-python


### Instalar todo:
```cmd
pip install -r requirements.txt
```

---

## 🛢️ Base de datos

### Nombre: ```bot```

### Tablas:

```sql
CREATE TABLE instructors (
    id INTEGER PRIMARY KEY,
    minimum BOOLEAN DEFAULT 0
);


CREATE TABLE weeks (
    id INTEGER PRIMARY KEY,
    date_start TEXT NOT NULL, 
    date_end TEXT NOT NULL,
    current BOOLEAN DEFAULT 0
);

CREATE TABLE sat_this_week (
    user_id INTEGER NOT NULL,
    week_id INTEGER NOT NULL,
    sat BOOLEAN DEFAULT 0,
    FOREIGN KEY(week_id) REFERENCES weeks(id)
);

CREATE TABLE weekly_counts (
    instructor_id INTEGER NOT NULL,
    week_id INTEGER NOT NULL,
    amount INTEGER NOT NULL,
    minimum BOOLEAN DEFAULT 0,
    UNIQUE(instructor_id, week_id)
    FOREIGN KEY(instructor_id) REFERENCES instructors(id)
    FOREIGN KEY(week_id) REFERENCES weeks(id)
);

CREATE TABLE daily_counts (
    instructor_id INTEGER NOT NULL, 
    date TEXT NOT NULL,
    count INTEGER NOT NULL,
    edited BOOLEAN DEFAULT 0,
    UNIQUE(instructor_id, date)
    FOREIGN KEY(instructor_id) REFERENCES instructors(id)
);

CREATE TABLE submissions (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    instructor_id INTEGER NOT NULL,
    date TEXT NOT NULL,
    week_id INTEGER NOT NULL,
    UNIQUE(user_id, week_id),
    FOREIGN KEY(instructor_id) REFERENCES instructors(id)
    FOREIGN KEY(week_id) REFERENCES weeks(id)
);

CREATE TABLE passed (
    submission_id INTEGER PRIMARY KEY,
    FOREIGN KEY(submission_id) REFERENCES submissions(id)
);

CREATE TABLE failed (
    submission_id INTEGER PRIMARY KEY,
    note TEXT NOT NULL,
    FOREIGN KEY(submission_id) REFERENCES submissions(id)
);

```
