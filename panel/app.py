from flask import Flask, redirect, request, abort, session, url_for, render_template, jsonify
import requests
import os
import sys
from datetime import datetime, date, time, timedelta
from zoneinfo import ZoneInfo
from functools import wraps
from dotenv import load_dotenv, set_key
import secrets
import re
from urllib.parse import urlencode, urlparse

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../bot")))
import db

loaded = load_dotenv(override=True)
if loaded is False:
    sys.exit('Error: No se pudo cargar el archivo .env. Asegúrate de que exista y tenga las variables necesarias.')

CLIENT_ID = os.getenv("CLIENT_ID")
CLIENT_SECRET = os.getenv("CLIENT_SECRET")
REDIRECT_URI = os.getenv("REDIRECT_URI")
OAUTH_SCOPE = "identify guilds"
DISCORD_BOT_TOKEN=os.getenv("TOKEN")
GUILD_ID=os.getenv("GUILD_ID")

KICK_MEMBERS = 0x2
BAN_MEMBERS = 0x4

argentina_tz = ZoneInfo("America/Argentina/Buenos_Aires")

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY")
if not app.secret_key:
    set_key(".env", "FLASK_SECRET_KEY", secrets.token_urlsafe(32))

# Configuración de sesión
from flask_session import Session
app.config.update(
    SESSION_PERMANENT=False,
    SESSION_TYPE="filesystem",
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SECURE=True,
    SESSION_COOKIE_SAMESITE="Lax",
)
Session(app)

@app.before_request
def ensure_csrf_token():
    if 'csrf_token' not in session:
        session['csrf_token'] = secrets.token_urlsafe(32)
    if request.method == 'POST':
        token = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token")
        if not token or not secrets.compare_digest(token, session["csrf_token"]):
            abort(403, description="CSRF token inválido")

def is_safe_redirect(target: str) -> bool:
    if not target or not target.startswith("/") or target.startswith("//") or target.startswith("/\\"):
        return False
    parsed = urlparse(target)
    return not parsed.netloc and not parsed.scheme

def login_required_API(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("user"):
            abort(401)
        if not session.get("kick_members") and not session.get("ban_members"):
            abort(403)
        return f(*args, **kwargs)
    return decorated

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("user"):
            # Guardar la URL solicitada
            session["next"] = request.full_path
            return redirect(url_for("login"))
        if not session.get("kick_members") and not session.get("ban_members"):
            return redirect(url_for("index"))
        return f(*args, **kwargs)
    return decorated

@app.route("/")
def index():
    notinstructor = True
    if session.get("kick_members") or session.get("ban_members"):
        notinstructor = False
    user = session.get("user")
    return render_template("index.html", user=user, notinstructor=notinstructor)

@app.route("/login")
def login():
    state = secrets.token_urlsafe(32)  # Generar un estado aleatorio para proteger contra CSRF
    session['oauth_state'] = state
    params = urlencode({
        "client_id": CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scope": OAUTH_SCOPE,
        "state": state,
    })
    return redirect(f'https://discord.com/api/oauth2/authorize?{params}')

@app.route("/callback")
def callback():
    state = request.args.get("state")
    expected_state = session.pop("oauth_state", None)
    if not state or not expected_state or not secrets.compare_digest(state, expected_state):
        abort(400, description="Estado OAuth inválido")

    code = request.args.get("code")
    if not code:
        abort(400, description="No se recibió el código")

    try:
        r = requests.post(
            "https://discord.com/api/oauth2/token",
            data={
                "client_id": CLIENT_ID,
                "client_secret": CLIENT_SECRET,
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": REDIRECT_URI,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=10,
        )
        r.raise_for_status()
        access_token = r.json()["access_token"]

        user_req = requests.get(
            "https://discord.com/api/users/@me",
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=10,
        )
        user_req.raise_for_status()
    except requests.RequestException:
        abort(502, description="Error al autenticar con Discord")

    perms = get_guild_permissions(access_token)
    session["user"] = user_req.json()
    session["kick_members"] = has_permission(perms, KICK_MEMBERS)
    session["ban_members"] = has_permission(perms, BAN_MEMBERS)

    next_url = session.pop("next", None)
    if next_url and is_safe_redirect(next_url):
        return redirect(next_url)
    return redirect(url_for("dashboard"))

@app.route("/dashboard")
@login_required
def dashboard():
    user = session.get("user")
    admin = False

    if session.get("ban_members"):
        admin = True
    elif not session.get("kick_members"):
        return render_template("index.html", user=user)
        
    date_str = request.args.get("date")
    try:
        date = datetime.fromisoformat(date_str).date() if date_str else datetime.now(argentina_tz).date()
    except (ValueError, TypeError, AttributeError):
        date = datetime.now(argentina_tz).date()

    today = date == datetime.now(argentina_tz).date()
    date_yesterday = date - timedelta(days=1)
    date_tomorrow = date + timedelta(days=1) if not today else None

    summary = request.args.get("summary") == "true"
    
    if summary:
        submissions = db.get_weekly_instructor_totals(date)
    else:
        submissions = get_dashboardsubmissons(date)
        
    week_intros = get_week_intros(date)
    
    # Obtener asistentes para cada intro
    for intro in week_intros:
        intro["assistants"] = get_assistants(intro["id"])
        weekdays = ["Lun", "Mar", "Mie", "Jue", "Vie", "Sab", "Dom"]
        intro["day"] = weekdays[intro["date"].weekday()]

    current_week = db.get_current_week() is not None
    
    all_instructors = db.get_all_instructors() if admin else []

    print(week_intros)

    return render_template(
        "dashboard.html", 
        user=user, 
        rows=submissions, 
        week_intros=week_intros, 
        all_instructors=all_instructors, 
        admin=admin, 
        date_yesterday=date_yesterday.isoformat(), 
        date=date.strftime("%d/%m/%Y"), 
        date_tomorrow=date_tomorrow.isoformat() if date_tomorrow else None, 
        today=today, 
        current_week=current_week,
        summary=summary
    )

@app.route("/admin/intro/<int:intro_id>/edit", methods=["POST"])
@login_required
def edit_intro(intro_id):
    if not session.get("ban_members"):
        abort(403)
    instructor_id = request.form.get("instructor_id")
    helper_id = request.form.get("helper_id")
    hour = (request.form.get("hour") or "").strip() or None

    if hour and not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", hour):
        abort(400, description="Formato de hora inválido (HH:MM)")

    try:
        instructor_id = int(instructor_id) if instructor_id else None
        helper_id = int(helper_id) if helper_id else None
    except ValueError:
        abort(400)

    with db.get_db() as conn:
        conn.execute(
            "UPDATE week_introductions SET instructor_id = ?, helper_id = ?, hour = ? WHERE id = ?",
            (instructor_id, helper_id, hour, intro_id),
        )
    return redirect(url_for("dashboard"))

@app.route("/instructor/<int:instructor_id>", methods=["GET"])
@login_required
def instructor(instructor_id):
    user = session.get("user")
    user_id = user["id"]
    instructor = get_userinfo(instructor_id)
    if not instructor:
        abort(404, description="Instructor not found")
    kickmembers = session.get("kick_members")
    banmembers = session.get("ban_members")

    if not kickmembers:
        return redirect(url_for("index"))
    
    elif not banmembers and instructor_id != user_id:
        return redirect(url_for("instructor", instructor_id=user_id))
    

    date_str = request.args.get("date")
    is_summary = date_str is None
    
    try:
        date = datetime.fromisoformat(date_str).date() if date_str else datetime.now(argentina_tz).date()
    except (ValueError, TypeError, AttributeError):
        date = datetime.now(argentina_tz).date()

    today = date == datetime.now(argentina_tz).date()
    date_yesterday = date - timedelta(days=1)
    date_tomorrow = date + timedelta(days=1) if not today else None

    if is_summary:
        submissions = db.get_instructor_weekly_counts_filled(int(instructor_id), date)
    else:
        submissions = get_submissions(int(instructor_id), date)
        
    week_intros = get_instructor_week_intros(int(instructor_id), date)
    
    for intro in week_intros:
        intro["assistants"] = get_assistants(intro["id"])
        weekdays = ["Lun", "Mar", "Mie", "Jue", "Vie", "Sab", "Dom"]
        intro["day"] = weekdays[intro["date"].weekday()]
    
    return render_template(
        "instructor.html", 
        user=user, 
        rows=submissions, 
        week_intros=week_intros, 
        instructor=instructor, 
        date_yesterday=date_yesterday.isoformat(), 
        date=date.strftime("%d/%m/%Y"), 
        date_tomorrow=date_tomorrow.isoformat() if date_tomorrow else None, 
        today=today,
        is_summary=is_summary
    )

@app.route("/instructor")
@login_required
def selfinstructor():
    user_id = session["user"]["id"]
    return redirect(url_for("instructor", instructor_id=user_id))    

@app.route("/user/<target_id>", methods=["GET"])
@login_required
def user_view(target_id):
    admin = False
    
    if session.get("ban_members"):
        admin = True
            
    user = session.get("user")
    target = get_userinfo(target_id)
    if not target:
        abort(404, description="User not found")
    
    date_str = request.form.get("date")
    try:
        date = datetime.fromisoformat(date_str).date()
    except (ValueError, TypeError, AttributeError):
        date = datetime.now(argentina_tz).date()

    today = False
    date_yesterday = date - timedelta(days=1)
    date_tomorrow = date + timedelta(days=1)

    if date == datetime.now(argentina_tz).date():
        today = True
        date_tomorrow = None

    rows = get_usersubmissions(target_id)
    intros = db.get_user_intros(int(target_id))
    # Convertir fechas a date y IDs a str para el template
    for intro in intros:
        intro["date"] = datetime.fromisoformat(intro["date"]).date()
        if intro.get("instructor_id") is not None:
            intro["instructor_id"] = str(intro["instructor_id"])

    return render_template(
        "user.html",
        user=user,
        target=target,
        rows=rows,
        intros=intros,
        admin=admin,
        perms=True,
        date_yesterday=date_yesterday.isoformat(),
        date=date.strftime("%d/%m/%Y"),
        date_tomorrow=date_tomorrow.isoformat() if date_tomorrow else None,
        today=today
    )

@app.route("/user")
@login_required
def user_redirect():
    target_id = request.args.get("user")
    if target_id:
        return redirect(url_for("user_view", target_id=target_id))
    return redirect(url_for("dashboard"))

@app.route("/weeks")
@login_required
def weeks():
    user = session.get("user")
    admin = session.get("ban_members", False)
    weeks_data = db.get_all_weeks_summary()
    # Convertir fechas de string a date para strftime en el template
    for week in weeks_data:
        week["date_start"] = date.fromisoformat(week["date_start"])
        week["date_end"] = date.fromisoformat(week["date_end"])
        for inst in week["instructors"]:
            inst["id"] = str(inst["id"])
        for intro in week["intros"]:
            intro["date"] = date.fromisoformat(intro["date"])
    return render_template("weeks.html", user=user, admin=admin, weeks=weeks_data)

@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("index"))

@app.route("/api/intro/<int:intro_id>")
@login_required_API
def api_intro_detail(intro_id):
    intro = db.get_intro_detail(intro_id)
    if intro is None:
        return jsonify({"error": "not found"}), 404
    # Discord IDs son int64 — convertir a string para evitar pérdida de precisión en JS
    for field in ("instructor_id", "helper_id"):
        if intro.get(field) is not None:
            intro[field] = str(intro[field])
    for att in intro.get("attendees", []):
        att["user_id"] = str(att["user_id"])
    return jsonify(intro)

@app.route("/db")
@login_required
def database():
    user_id = session["user"]["id"]  # usar ID del usuario logueado
    with db.get_db() as conn:
        cursor = conn.execute("SELECT * FROM instructors WHERE id = ?", (user_id,))
        rows = cursor.fetchall()
        return jsonify([dict(row) for row in rows])

@app.route("/api/dashboard_data")
@login_required_API
def dashboard_data():
    user_input = request.args.get("input", "").strip()

    if not user_input.isdigit():
        return jsonify([])

    results = []
    with db.get_db() as conn:
        # Buscar como usuario
        cursor = conn.execute(
            "SELECT id, username, avatar FROM users WHERE id = ?",
            (user_input,)
        )
        user = cursor.fetchone()
        print(user)
        if user:
            results.append({
                "type": "user",
                "id": str(user["id"]),
                "username": user["username"],
                "avatar": user["avatar"]
            })

        # Buscar como instructor
        cursor = conn.execute(
            "SELECT i.id, i.username, u.avatar FROM instructors i JOIN users u ON i.id = u.id WHERE i.id = ?",
            (user_input,)
        )
        instructor = cursor.fetchone()
        if instructor:
            results.append({
                "type": "instructor",
                "id": str(instructor["id"]),
                "username": instructor["username"],
                "avatar":  instructor["avatar"]
            })
    print(results)
    return jsonify(results)

def get_guild_permissions(access_token: str) -> int:
    try:
        r = requests.get(
            'https://discord.com/api/users/@me/guilds',
            headers = {"Authorization": f"Bearer {access_token}"},
            timeout=10,
        )
        r.raise_for_status()
        guilds = r.json()
    except requests.RequestException as e:
        return 0
    if not isinstance(guilds, list):
        return 0
    for guild in guilds:
        if str(guild.get("id")) == str(GUILD_ID):
            return int(guild.get("permissions", 0))
    return 0

def has_permission(perms, permission_flag):
    return (perms & permission_flag) == permission_flag

def get_autocomplete(id):
    with db.get_db() as conn:
        cursor = conn.cursor
        cursor.execute(
            """
            SELECT 
            i.id, 
            i.username,
            u.avatar
            FROM instructors i
            LEFT JOIN users u ON i.id = u.id
            WHERE i.id = ?
            """, (id,)
        )
        instructor = cursor.fetchone()
        cursor.execute(
            """
            SELECT id,
            avatar,
            username 
            FROM users
            WHERE id = ?
            """, (id,)
        )
        user = cursor.fetchone()
        return [instructor, user]

def get_submissions(instructor_id, date):
    with db.get_db() as conn:
        cursor = conn.cursor()

        # Usamos el parámetro date que viene de la ruta
        # Y formateamos como YYYY-MM-DD para coincidir con la query manual que funciona
        start_date = date.isoformat()
        end_date = (date + timedelta(days=1)).isoformat()
        cursor.execute(
            """
            SELECT
                s.user_id,
                u.username,
                u.avatar,
                s.datetime,
                CASE
                    WHEN p.submission_id IS NOT NULL THEN 'passed'
                    WHEN f.submission_id IS NOT NULL THEN 'failed'
                    ELSE 'unknown'
                END AS status,
                f.note
            FROM submissions s
            LEFT JOIN users u ON s.user_id = u.id
            LEFT JOIN passed p ON s.id = p.submission_id
            LEFT JOIN failed f ON s.id = f.submission_id
            WHERE s.instructor_id = ?
            AND s.datetime >= ?
            AND s.datetime < ?
            ORDER BY s.datetime DESC;
            """,
            (
                instructor_id,
                start_date,
                end_date
            )
        )


        rows = cursor.fetchall()
        submissions = [dict(row) for row in rows]

        # Formateo de hora
        for submission in submissions:
            submission["datetime"] = datetime.fromisoformat(
                submission["datetime"]
            ).strftime("%H:%M")

        return submissions

def get_userinfo(user_id):
    with db.get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id, username, avatar
            FROM users
            WHERE id = ?
            """, (user_id,)
        )
        user = cursor.fetchone()
        
        if user is None:
            cursor.execute(
                """
                SELECT id, username, NULL as avatar
                FROM instructors
                WHERE id = ?
                """, (user_id,)
            )
            user = cursor.fetchone()
        
        print(user)
        return user
    
def get_usersubmissions(user_id):
    with db.get_db() as conn:            
        cursor = conn.cursor()
        
        cursor.execute(
        """        
        SELECT 
            s.*,
            i.username AS instructor_name,
            u.avatar,
            CASE
                WHEN p.submission_id IS NOT NULL THEN 'passed'
                WHEN f.submission_id IS NOT NULL THEN 'failed'
                ELSE 'unknown'
            END AS status,
            f.note
        FROM submissions s
        LEFT JOIN instructors i
            ON s.instructor_id = i.id
        LEFT JOIN passed p
            ON s.id = p.submission_id
        LEFT JOIN failed f
            ON s.id = f.submission_id
        LEFT JOIN users u
            ON i.id = u.id
        WHERE s.user_id = ?
        ORDER BY s.datetime DESC;
        """, (user_id,)
        )
        submissions = cursor.fetchall()
        submissions = [dict(row) for row in submissions]

        for submission in submissions:
            submission["datetime"] = datetime.fromisoformat(
                submission["datetime"]
            ).strftime("%d/%m/%Y")
        return submissions
    
def get_dashboardsubmissons(date: date):
    with db.get_db() as conn:
        if date == datetime.now(argentina_tz).date(): # Quiero que si se está consultando sobre hoy, se devuelva solo la hora
            strf = "%H:%M"
        else:
            strf = "%d/%m/%Y"
        cursor = conn.cursor()
        cursor.execute(
        """        
        SELECT 
            s.*,
            i.username AS instructor_name,
            i.id AS instructor_id,
            u.username AS user_name,
            u.avatar AS user_avatar,
            CASE
                WHEN p.submission_id IS NOT NULL THEN 'passed'
                WHEN f.submission_id IS NOT NULL THEN 'failed'
                ELSE 'unknown'
            END AS status,
            f.note
        FROM submissions s
        LEFT JOIN instructors i
            ON s.instructor_id = i.id
        LEFT JOIN users u
            ON s.user_id = u.id
        LEFT JOIN passed p
            ON s.id = p.submission_id
        LEFT JOIN failed f
            ON s.id = f.submission_id
        WHERE s.datetime >= ?
        AND s.datetime < ?
        ORDER BY datetime DESC;
        """, (date.isoformat(), (date + timedelta(days=1)).isoformat())
        )
        submissions = cursor.fetchall()

        submissions = [dict(row) for row in submissions]
        for submission in submissions:
            submission["datetime"] = datetime.fromisoformat(
                submission["datetime"]
            ).strftime(strf)
        return submissions
    
def get_week_intros(fecha: date):
    with db.get_db() as conn:
        cursor = conn.cursor()
        
        # Primero buscar la semana que corresponde a esa fecha
        cursor.execute("SELECT id FROM weeks WHERE date_start <= ? AND date_end >= ?", (fecha.isoformat(), fecha.isoformat()))
        week = cursor.fetchone()
        
        if not week:
            # Si no hay semana, devolver solo la info del día suelto si existiera
            intro = get_intro(fecha)
            return [intro] if intro else []
            
        cursor.execute(
        """
        SELECT 
            u.avatar, 
            u.username AS instructor, 
            u.id AS instructor_id, 
            w.done AS status, 
            w.id,
            w.hour, 
            w.date
        FROM week_introductions w
        LEFT JOIN users u 
            ON w.instructor_id = u.id
        WHERE week_id = ?
        ORDER BY w.date ASC
        """, (week["id"],)
        )
        
        rows = cursor.fetchall()
        intros = []
        for row in rows:
            if row["instructor_id"]:
                r = dict(row)
                r["date"] = date.fromisoformat(r["date"])
                intros.append(r)
                
        return intros

def get_intro(fecha: date):
    with db.get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
        """
        SELECT 
            u.avatar, 
            u.username AS instructor, 
            u.id AS instructor_id, 
            w.done AS status, 
            w.id,
            w.hour, 
            w.date
        FROM week_introductions w
        LEFT JOIN users u 
            ON w.instructor_id = u.id
        WHERE date = ?
        """, (fecha.isoformat(),)
        )

        row = cursor.fetchone()
        if not row:
            return None
        
        row = dict(row)
        row["date"] = date.fromisoformat(row["date"])

        return row if row["instructor_id"] else None

def get_instructor_week_intros(instructor_id: int, fecha: date):
    with db.get_db() as conn:
        cursor = conn.cursor()
        
        cursor.execute("SELECT id FROM weeks WHERE date_start <= ? AND date_end >= ?", (fecha.isoformat(), fecha.isoformat()))
        week = cursor.fetchone()
        
        if not week:
            return []
            
        cursor.execute(
        """
        SELECT 
            u.avatar, 
            u.username AS instructor, 
            u.id AS instructor_id, 
            h.username AS helper_username,
            w.done AS status, 
            w.id,
            w.hour, 
            w.date
        FROM week_introductions w
        LEFT JOIN users u 
            ON w.instructor_id = u.id
        LEFT JOIN users h
            ON w.helper_id = h.id
        WHERE w.week_id = ? AND w.instructor_id = ?
        ORDER BY w.date ASC
        """, (week["id"], instructor_id)
        )
        
        rows = cursor.fetchall()
        intros = []
        for row in rows:
            r = dict(row)
            r["date"] = date.fromisoformat(r["date"])
            intros.append(r)
                
        return intros

def get_assistants(intro_id):
    with db.get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT
                u.avatar,
                u.username,
                u.id,
                a.intro_id
            FROM attendance a
            LEFT JOIN users u
                ON a.user_id = u.id
            WHERE intro_id = ?
            """, (intro_id,)
        )
        rows = cursor.fetchall()
        return [dict(row) for row in rows]