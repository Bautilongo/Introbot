from discord.ext import tasks
import discord
from datetime import datetime, date, time, timedelta
import asyncio
from dotenv import load_dotenv
import os


from .. import db

#
# Task que se dispara cuando se termina la semana
#

load_dotenv()
WEEK_LOGS_CHANNEL_ID = int(os.getenv("WEEK_LOGS_CHANNEL_ID"))
GUILD_ID = int(os.getenv("GUILD_ID"))

async def minimum(client, week):

    # Obtener los mínimos de cada día del instructor
    instructors_week = db.get_instructors_week(week)


    # Construir los mensajes (pueden ser varios por el límite de 2000 chars)
    messages = build_message(instructors_week, week)
    
    # Obtener el canal en cache, sino por API
    channel = client.get_channel(WEEK_LOGS_CHANNEL_ID)
    if not channel:
        channel = await client.fetch_channel(WEEK_LOGS_CHANNEL_ID)
    
    # Enviar los mensajes uno por uno
    for msg in messages:
        await channel.send(msg)
    await channel.send("[**Ver detalles**](<https://xenomorphyk.one/weeks>)")

#
# Función para armar el mensaje
#

def build_message(instructors_week, week):

    # Parsear las fechas de la semana (vienen del DB como strings ISO)
    start_date = date.fromisoformat(week["date_start"])
    end_date = date.fromisoformat(week["date_end"])

    # Creamos una lista con los objetos date que "debería" haber en la semana
    weekdays = [
        start_date + timedelta(days=i)
        for i in range((end_date - start_date).days + 1)
    ]
            
    header = f"## Resumen de la semana `{start_date.strftime('%d/%m')}` - `{end_date.strftime('%d/%m')}` \n\n"
    
    messages = []
    current_content = header
    
    for row in instructors_week:
        instructor_id = row["instructor"]["id"]
        minimum_val = row["instructor"]["minimum"]
        counts = row["counts"]
        total = sum(c["count"] for c in counts)

        field_header = f"**<@{instructor_id}>** \u2014 {total} orales\n\n"
        field_content = ""
        
        for day in weekdays:
            day_iso = day.isoformat()
            # Buscar si el instructor tiene un registro para este día
            entry_data = next((c for c in counts if c["date"] == day_iso), None)
            
            count_val = entry_data["count"] if entry_data else 0
            
            # Construir la línea para el día actual
            date_display = day.strftime("%d/%m")
            met_minimum = count_val >= minimum_val
            status_icon = "<:tickardo:1499099124971212910>" if met_minimum else "<:nop:1499099093786427532>"

            entry = f"{status_icon} `{date_display}`: {count_val}/{minimum_val} **[ver](<https://xenomorphyk.one/instructor/{instructor_id}?date={day_iso}>)**\n"
            field_content += entry
        
        instructor_summary = field_header + field_content + "\n"
        
        # El límite de Discord es 2000, dejamos un margen de seguridad
        if len(current_content) + len(instructor_summary) > 1950:
            messages.append(current_content.strip())
            current_content = instructor_summary
        else:
            current_content += instructor_summary
    
    if current_content:
        messages.append(current_content.strip())
        
    return messages
