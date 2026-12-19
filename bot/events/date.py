from discord.ext import tasks
import discord
from datetime import datetime, date, time, timedelta
import asyncio
from zoneinfo import ZoneInfo
from dotenv import load_dotenv
import os
import json

from .. import db
from bot.events.week import opos

argentina_tz = ZoneInfo("America/Argentina/Buenos_Aires")

load_dotenv()
LOGS_CHANNEL_ID = int(os.getenv("LOGS_CHANNEL_ID"))
WEEK_RANGES = json.loads(os.getenv("WEEK_RANGES"))

#
# Task que se ejecuta siempre comprobando la fecha cuando se hacen las 00
#

def setup_date_event(client):

    @tasks.loop(minutes=180)
    async def date_event():
        # Comprobar la fecha y llamar a las funciones necesarias

        # Obtener fecha
        date_ = datetime.now(argentina_tz).date()

        # Comprobar si se está en una semana y qué semana es
        # Si las semanas son 01-07, 12-19, 24-28 se devuelven como ["kind"] = 0, 1 o 2
        week = week_info(date_)

        week_ranges = [range(start, end + 1) for start, end in WEEK_RANGES]

        # Si la semana existe:
        if week:
            print("hay week")

            date_end = date.fromisoformat(week["date_end"])

            start_day = date.fromisoformat(week["date_start"]).day
            end_day = date_end.day
            # Variable para saber si la los días de inicio y fin están en week_ranges,
            # o sea la semana está bien creada
            range_ = next((i for i, r in enumerate(week_ranges) if start_day in r and end_day in r), None)

            if range_ is None:
                channel = client.get_channel(LOGS_CHANNEL_ID)
                if not channel:
                    channel = await client.fetch_channel(LOGS_CHANNEL_ID)
                await channel.send("`❌` La semana actual está mal construida")

        # Si la semana no existe:  
        else:
            print("No hay week")
            # range_ para saber si deberíamos estar en una semana, y de qué periodo 
            print(week_ranges)
            range_ = next((i for i, r in enumerate(week_ranges) if date_.day in r), None)
            if range_ is None:
                print("no deberíamos estar en una week")
                return
            
            print("deberíamos tener una week, construyendo...")
            # Rangos de días de cada semana del periodo actual
            week_durations = [[min(r), max(r)] for r in week_ranges]

            # Construir fechas de inicio y fin usando el mes y año actuales
            year, month = date_.year, date_.month
            start_day, end_day = week_durations[range_]

            start_date = date(year, month, start_day)
            end_date = date(year, month, end_day)

            print("llamando a opos...")
            await opos(start_date, end_date, client, range_)
            

    # Esperar que el bot se inicie antes de que se ejecute todo
    @date_event.before_loop
    async def before_event():
       await client.wait_until_ready()

    date_event.start()


#
# Funciones auxiliares
#

# Función week_info para obtener la información de la semana en la que se está, si se está en una
def week_info(date_: date):

    date_str = date_.isoformat()

    with db.get_db() as conn:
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
