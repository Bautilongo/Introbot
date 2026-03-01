from discord.ext import tasks
import discord
from datetime import datetime, timedelta, time, date
import asyncio
import pytz
from dotenv import load_dotenv
import os

from .. import db

load_dotenv()
GENERAL_CHANNEL_ID = int(os.getenv("GENERAL_CHANNEL_ID"))
GUILD_ID = int(os.getenv("GUILD_ID"))
INSTRUCTOR_ROLE_ID = int(os.getenv("INSTRUCTOR_ROLE_ID"))
INTRO_PANEL_CHANNEL_ID = int(os.getenv("INTRO_PANEL_CHANNEL_ID"))

ARG_TZ = pytz.timezone("America/Argentina/Buenos_Aires")

def is_noon():
    now = datetime.now(ARG_TZ)
    return now.hour == 12 and now.minute == 0

async def setup_noon_event(client):  # TODO

    while True:
        now = datetime.now(ARG_TZ)
        # Próximo mediodía
        next_noon = now.replace(hour=12, minute=0, second=0, microsecond=0)
        if now >= next_noon:
            next_noon += timedelta(days=1)

        wait_seconds = (next_noon - now).total_seconds()
        await asyncio.sleep(wait_seconds)  # duerme hasta las 12:00 exacto

        if channel:
            await channel.send("☀️ ¡Es mediodía!")


async def setup_noon_event(client):
    @tasks.loop(minutes=30)
    async def at_noon_event():
        occupied_days = db.get_occupied_days()
        time = check_time() 
        
        if time and check_today_occupied(occupied_days) is None: # Si pasaron las 16hs y no se registró ninguna introducción,
            # Se manda un mensaje al general etiquetando a todos los instructores
            guild = client.get_guild(GUILD_ID)
            general = client.get_channel(GENERAL_CHANNEL_ID)
            instructor_role = discord.utils.get(guild.roles, id=INSTRUCTOR_ROLE_ID)
            if general:
                await general.send(f"{instructor_role.mention}, no hay una introducción registrada para hoy. Por favor, reclamen el día en <#{INTRO_PANEL_CHANNEL_ID}> lo más pronto posible.")
        elif 

            



    at_noon_event.start()


def check_time() -> bool: # Devuelve True si ya pasaron las 15hs
    current_time = datetime.now(ARG_TZ).time()
    if current_time >= time(16, 0):
        return True
    else:
        return 

def check_today_occupied(days) -> time | None: # Devuelve la hora en datetime.time para la introducción del día o None si no está registrada
    today = datetime.now(ARG_TZ).date()
    for day in days:
        if date.fromisoformat(day["date"]) == today:
            return time.fromisoformat(day["hour"]) if day["hour"] else None
    return None
    
def check_today_done(days) -> bool:
    today = datetime.now(ARG_TZ).date()
    for day in days:
        if date.fromisoformat()