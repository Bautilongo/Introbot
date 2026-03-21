from discord.ext import tasks
import discord
from datetime import datetime, date, time, timedelta
import asyncio
from zoneinfo import ZoneInfo
from dotenv import load_dotenv
import os

from .. import db
from bot.events.week import opos
from bot.events.minimum import minimum

argentina_tz = ZoneInfo("America/Argentina/Buenos_Aires")

load_dotenv()
LOGS_CHANNEL_ID = int(os.getenv("LOGS_CHANNEL_ID"))

#
# Task que se ejecuta siempre comprobando la fecha cuando se hacen las 00
#

def setup_date_event(client):

    @tasks.loop(minutes=30) # @tasks.loop(time=time(0, 0, tzinfo=argentina_tz))
    async def date_event():
        # Comprobar la fecha y llamar a las funciones necesarias

        # Obtener fecha
        date_ = datetime.now(argentina_tz).date()

        # Comprobar si se está en una semana y qué semana es
        # Las semanas son 01-07, 12-19, 24-28 y se devuelven como ["kind"] = 0, 1 o 2
        week = week_info(date_)

        week_ranges = [[1, 2, 3, 4, 5, 6, 7], [12, 13, 14, 15, 16, 17, 18, 19], [24, 25, 26, 27, 28]]

        # Si la semana existe:
        if week:
            print("hay week")
            start_day = date.fromisoformat(week["date_start"]).day
            end_day = date.fromisoformat(week["date_end"]).day
            # Variable para saber si la los días de inicio y fin están en week_ranges,
            # o sea la semana está bien creada
            range_ = next((i for i, r in enumerate(week_ranges) if start_day and end_day in r), None)

            if date.fromisoformat(week["date_end"]) < date_:
                print("terminando la semana...")
                # Enviar resumen de mínimos antes de terminar la semana
                channel = client.get_channel(LOGS_CHANNEL_ID)
                if not channel:
                    channel = await client.fetch_channel(LOGS_CHANNEL_ID)
                await minimum(client, week)
                
                # Terminar la semana
                db.end_week(week["id"])

            elif not range_:
                channel = client.get_channel(LOGS_CHANNEL_ID)
                if not channel:
                    channel = client.fetch_channel(LOGS_CHANNEL_ID)
                await channel.send("`❌` La semana actual está mal construida")

        # Si la semana no existe:  
        else:
            # range_ para saber si deberíamos estar en una semana, y en qué periodo estamos
            range_ = next((i for i, r in enumerate(week_ranges) if date_.day in r), None)
            if not range_:
                return
            
            # Rangos de días de cada semana del periodo actual
            week_durations = [[1, 7], [12, 19], [24, 28]]

            # TODO: evitar que se cree una semana incorrecta si la función se ejecuta
            # cuando no es el primer día del periodo

            # Construir fechas de inicio y fin usando el mes y año actuales
            year, month = date_.year, date_.month
            start_day, end_day = week_durations[range_]

            start_date = date(year, month, start_day)
            end_date = date(year, month, end_day)

            await opos(start_date, end_date, client, range_)
            

    # Simplemente un decorador que espera que el bot se inicie antes de que se ejecute todo
    @date_event.before_loop
    async def before_event():
       await client.wait_until_ready()

    date_event.start()


#
# Funciones auxiliares
#

# Función week para obtener la información de la semana en la que se está, si se está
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
