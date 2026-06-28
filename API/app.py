from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from dotenv import load_dotenv
import os
from contextlib import asynccontextmanager
import aiosqlite
import sqlite3
import secrets
import hashlib
import bcrypt
from zoneinfo import ZoneInfo
from datetime import datetime, timedelta, time, date, timezone

# mis errores
from errors import AppError, AuthError, DuplicateUser

app = FastAPI(title="Introbot API") 
load_dotenv("../.env")  
DB_PATH: str = os.getenv("DB_PATH") or ""   

assert DB_PATH

argentina_tz = ZoneInfo("America/Argentina/Buenos_Aires")

# LO DE ABAJO ESTÁ EN PROCESO   
class LoginRequest(BaseModel):  
    user: str   
    password: str   

class Token:    
    def __init__(self, user):   
        pass    
# LO DE ARRIBA ESTÁ EN PROCESO  

@asynccontextmanager    
async def get_db(): 
    db = await aiosqlite.connect(DB_PATH)   

    db.row_factory = aiosqlite.Row  

    await db.execute("PRAGMA foreign_keys = ON")
    try:
        yield db
    finally:
        await db.close()

async def create_user(username, password) -> int:
    async with get_db() as conn:
        cursor = await conn.cursor()
        hashed = bcrypt.hashpw(
            password.encode(),
            bcrypt.gensalt()
        )
        try:
            await cursor.execute("INSERT INTO users (username, password_hash, created_at) VALUES(?, ?, ?)", (username, hashed.decode(), datetime.now(timezone.utc)))
        except sqlite3.IntegrityError:
            raise DuplicateUser("Este usuario ya existe")
        else:
            return 0

async def validate_user(username, password) -> int | None:
    async with get_db() as conn:
        cursor = await conn.cursor()
        await cursor.execute("SELECT id, password_hash FROM users WHERE username = ?", (username,))
        user = await cursor.fetchone()
        if user is None:
            return None
        # comparamos la password con el hash guardado con bcrypt
        if bcrypt.checkpw(password.encode(), user["password_hash"].encode()):
            return user["id"]   
        return None

async def generate_token(username, password, period: timedelta): # expires should be expressed in hours
    user_id = await validate_user(username, password) is None

    if user_id is None: return

    token = secrets.token_urlsafe(32)
    hash = hashlib.sha256(token.encode()).hexdigest()

    now = datetime.now(argentina_tz)

    expires = now + period

    async with get_db() as conn:
        cursor = await conn.cursor()
        await cursor.execute("INSERT INTO sessions (token_hash, user_id, created_at, expires_at) VALUES(?, ?, ?, ?)", (hash, user_id, now, expires))


# 1. GET Root Endpoint
@app.get("/")
async def read_root():
    return {"message": "Welcome to Introbot API"}

# 2. POST Endpoint: Create an item (Uses Request Body)
@app.post("/token")
async def create_item(data: LoginRequest):
    return {
        "user": data.user,
        "token": token.token,
        "expires": token.expires
    }
