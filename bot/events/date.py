from discord.ext import tasks
import discord
from datetime import datetime, date, time, timedelta
import asyncio
from zoneinfo import ZoneInfo

argentina_tz = ZoneInfo("America/Argentina/Buenos_Aires")

#
# Task que se ejecuta siempre comprobando la fecha cuando se hacen las 00
#

def setup_date_event(client):

    @tasks.loop(time=time(0, 0, tzinfo=argentina_tz))
    async def date_event():
        # Comprobar la fecha y llamar minimum.py si es necesario

    @date_event.before_loop
    async def before_event():
       await client.wait_until_ready()

    date_event.start()
