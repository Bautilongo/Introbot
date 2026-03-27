# 🤖 BOTV2 - Discord Bot con Registro de Orales y Herramientas de Moderación

Este bot está pensado para servidores educativos o de rol, y permite registrar actividades como correcciones orales, gestionar introducciones, editar mensajes, y obtener Steam Hexes de usuarios.

---

## 📂 Estructura del proyecto

```
Introbot/
├──bot/
|   ├── commands/ # Comandos slash modularizados (intro, steam, orales, etc.)
|   ├── db.py # Acceso a base de datos MySQL
|   ├── counts.py # Listener para contar orales automáticamente
├──main.py # Punto de entrada principal del bot
├──panel/
|   ├── app.py
|   ├── ```.env```
|   ├── templates/
|   |   ├── dashboard.html
|   |   ├── index.html
|   |   ├── instructor.html
|   |   ├── layout.html
|   |   ├── user.html
|   ├── static/
|       ├── css/
|       |   ├── styles.css
|       ├── images/
├── .env
```

---

##  📃 Requisitos

### 🐍 Python >= 3.9  
(Por uso de `discord.py 2.2.2` con comandos `app_commands`)

### 📦 Paquetes:

discord.py==2.2.2
flask
aiohttp
zoneinfo
datetime
requests
mysql-connector-python


### ⬇️ Instalar todo:
```cmd
pip install -r requirements.txt
```

---

### ⚙️ Variables de entorno

1. Ubicada en Introbot/bot/panel/.env

```cmd
CLIENT_SECRET="Client secret obtenido en el developer portal"
CLIENT_ID=Client id obtenido en el dev portal
REDIRECT_URI="http://tuip:tupuerto/callback" REM Puede ser localhost:5000 si se usa flask y nginx, pero si no se usa nginx debe exponerse (flask solo escucha localhost por defecto, así que habría que cambiarlo si se lo desea exponer aunque NO se debe hacer en producción)
TOKEN="Token del bot de discord obtenido en el developer portal"
GUILD_ID=El id del servidor principal en el que se quiere usar el bot
```

2. Ubicada en Introbot/.env

```cmd
TOKEN="Token del bot de discord obtenido en el developer portal"
GUILD_ID=El id del servidor principal en el que se quiere usar el bot
HEARTBEAT_GUILD_ID=El id del servidor secundario al que se va a enviar el heartbeat
HEARTBEAT_CHANNEL_ID=El id del canal al que se va a enviar el heartbeat
INTRO_CHANNEL_ID=El id del canal de voz en el que se van a dar las introducciones
INTRO_PANEL_CHANNEL_ID=El id del canal en el que se van a enviar el panel para reclamar los días de introducciones
STEAM_CHANNEL_ID=El id del canal en el que se van a enviar los steam hexadecimales
INTRO_ROLE_ID=El id del rol de introducción
REGISTER_CHANNEL_ID=El id del canal al que se envían los logs de orales 
PASSED_CHANNEL_ID=El id del canal al que se envían los aprobados
FAILED_CHANNEL_ID=El id del canal al que se envían los desaprobados
INSTRUCTOR_ROLE_ID=El id del rol de instructor

DB_PATH=C://Users//User//Desktop//Introbot//bot//bot.db     REM La ruta absoluta al archivo .db
        ~/Introbot/bot/bot.db
```

---

## 🛢️ Base de datos

### Nombre: ```bot.db```

### Tablas:

```sql
CREATE TABLE weekly_counts (
    instructor_id INTEGER NOT NULL,
    week_id INTEGER NOT NULL,
    amount INTEGER NOT NULL,
    minimum BOOLEAN DEFAULT 0,
    UNIQUE(instructor_id, week_id)
    FOREIGN KEY(instructor_id) REFERENCES instructors(id)
    FOREIGN KEY(week_id) REFERENCES weeks(id)
);
CREATE TABLE submissions (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    instructor_id INTEGER NOT NULL,
    datetime TEXT NOT NULL,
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
CREATE TABLE daily_counts (
    instructor_id INTEGER NOT NULL,
    date TEXT NOT NULL,
    count INTEGER NOT NULL,
    edited BOOLEAN DEFAULT 0,
    UNIQUE(instructor_id, date)
    FOREIGN KEY(instructor_id) REFERENCES instructors(id)
);
CREATE TABLE sat_this_week (
    user_id INTEGER NOT NULL,
    week_id INTEGER NOT NULL,
    sat BOOLEAN DEFAULT 0,
    FOREIGN KEY(week_id) REFERENCES weeks(id)
);
CREATE TABLE users (
        id INTEGER PRIMARY KEY,
        username TEXT NOT NULL,
        avatar TEXT NOT NULL
);
CREATE TABLE instructors (
        id INTEGER PRIMARY KEY,
        minimum INTEGER NOT NULL DEFAULT 0,
        username TEXT NOT NULL, 
        on_leave INTEGER DEFAULT 0);
CREATE TABLE attendance (
        intro_id INTEGER NOT NULL,
        user_id INTEGER NOT NULL,
        PRIMARY KEY(intro_id, user_id)
);
CREATE TABLE week_introductions (
    id INTEGER PRIMARY KEY,
    week_id INTEGER NOT NULL,
    date TEXT NOT NULL,
    instructor_id INTEGER,
    announced INTEGER DEFAULT 0,
    done INTEGER DEFAULT 0,
    hour TEXT,
    message_id INTEGER, helper_id INTEGER,
    UNIQUE(week_id, date),
    FOREIGN KEY(week_id) REFERENCES weeks(id)
);
CREATE TABLE weeks (
    id INTEGER PRIMARY KEY,
    date_start TEXT NOT NULL,
    date_end TEXT NOT NULL,
    message_id INTEGER,
    kind INTEGER NOT NULL,
    ended INTEGER NOT NULL DEFAULT 0
);
```