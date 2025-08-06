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
CREATE TABLE passed (
    user_id BIGINT PRIMARY KEY,
    instructor_id BIGINT NOT NULL,
    date DATE NOT NULL
);
CREATE TABLE oral_submissions (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id BIGINT NOT NULL,
    date DATE NOT NULL,
    count INT NOT NULL,
    UNIQUE KEY unique_user_date (user_id, date)
);
CREATE TABLE failed (
    user_id BIGINT NOT NULL,
    instructor_id BIGINT NOT NULL,
    date DATE NOT NULL,
    note TEXT,
    PRIMARY KEY (user_id, date)
);
```
