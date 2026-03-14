from discord.ext import tasks
import discord
from datetime import datetime, date, time, timedelta
import asyncio
from zoneinfo import ZoneInfo

from .. import db
from bot.events.week import opos

argentina_tz = ZoneInfo("America/Argentina/Buenos_Aires")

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

        # Si la semana existe:
        if week:
            if date.fromisoformat(week["date_end"]) < date_:
                # Terminar la semana
                db.end_week(week["id"])
            
        else:
            week_ranges = [[1, 2, 3, 4, 5, 6, 7], [12, 13, 14, 15, 16, 17, 18, 19], [24, 25, 26, 27, 28]]
            range_ = next((i for i, r in enumerate(week_ranges) if date_.day in r), None)

            if not range:
                return
            
            week_durations = {0: 7, 1: 8, 2: 5}
            duration = week_durations[range_]

            end_date = date_ + timedelta(days=duration)
            await opos(date_, end_date, client, range_)
            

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
