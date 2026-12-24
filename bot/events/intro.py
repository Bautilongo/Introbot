from discord.ext import tasks
import discord
from datetime import datetime, timedelta, time, date
import asyncio
import re
from dotenv import load_dotenv
from zoneinfo import ZoneInfo
import os

from .. import db

load_dotenv() # Permite abrir el archivo .env
GENERAL_CHANNEL_ID = int(os.getenv("GENERAL_CHANNEL_ID"))
GUILD_ID = int(os.getenv("GUILD_ID"))
INSTRUCTOR_ROLE_ID = int(os.getenv("INSTRUCTOR_ROLE_ID"))
INTRO_PANEL_CHANNEL_ID = int(os.getenv("INTRO_PANEL_CHANNEL_ID"))
INTRO_ROLE_ID = int(os.getenv("INTRO_ROLE_ID"))
ANNOUNCES_CHANNEL_ID = int(os.getenv("ANNOUNCES_CHANNEL_ID"))

ARG_TZ = ZoneInfo("America/Argentina/Buenos_Aires")

def build_intro_announce(intro_role, instructor_id, date, hour, last_day): # Permite construir el mensaje que se envía a anuncios

    message_cond = None

    if not last_day:
        message_cond = """No se preocupen si no pueden asistir, el resto de la semana se realizarán más introducciones\n"""
    else:
        message_cond = """Si no asisten a esta introducción, deberán esperar a las siguientes oposiciones\n"""

    message = (f"""
    ## {intro_role.mention} \n
Se les informa que el día {date.strftime('%d/%m')} se estará realizando una introducción a cargo de <@{instructor_id}> \n
Horario: `{hour}` \n\n
**SEAN PUNTUALES!** \n
Si entran  o salen dentro de la introducción tendran que rehacerla \n\n
Por favor, antes de asistir, enviar su STEAM HEXADECIMAL a <#1329623820792889427> \n\n
""" + message_cond
    )

    return message

async def intro_event(client):
    print(db.get_current_week())
    if db.get_current_week() is None:
        return

    occupied_days = db.get_occupied_days()
    if occupied_days is None:
        return
    t = check_time() 
    today_occupied = check_today_occupied(occupied_days)
    done = check_today_announced(occupied_days)

    if t and today_occupied is None and not done: # Si pasaron las 16hs y no se registró ninguna introducción,
        # Se manda un mensaje al general etiquetando a todos los instructores
        guild = client.get_guild(GUILD_ID)
        if not guild:
            return
        general = guild.get_channel(GENERAL_CHANNEL_ID)
        instructor_role = discord.utils.get(guild.roles, id=INSTRUCTOR_ROLE_ID)
        if general:
            await general.send(f"{instructor_role.mention}, no hay una introducción registrada para hoy. Por favor, reclamen el día en <#{INTRO_PANEL_CHANNEL_ID}> lo más pronto posible.")
        else:
            print("NO SE ENCONTRO GENERAL")
    elif today_occupied and not done and t:
        # Se manda un mensaje a anuncios informando la introducción
        guild = client.get_guild(GUILD_ID)
        if not guild:
            return
        announces = guild.get_channel(ANNOUNCES_CHANNEL_ID)
        role = discord.utils.get(guild.roles, id=INTRO_ROLE_ID)
        if announces:
            message = await announces.send(build_intro_announce(role, today_occupied["instructor_id"], date.fromisoformat(today_occupied["date"]), today_occupied["hour"], check_last_day(today_occupied["id"])))
            view = ConfirmAssistance(today_occupied["id"])
            await message.edit(view=view)
            set_today_announced(message.id, today_occupied["id"]) # registra en la db que esa introducción ya se realizó (aunque no, pero ya no hay que mandar el anuncio otra vez), y el mensaje
    elif done:
        print("YA SE MANDO EL MENSAJE")
        return

#
# FUNCION DE LOOP
#

def setup_intro_event(client):

    @tasks.loop(minutes=30)
    async def intro_event_loop():
        await intro_event(client)

    intro_event_loop.start()

#
# FUNCIONES AUXILIARES Y DE DB
#

def check_time() -> bool:
    current_time = datetime.now(ARG_TZ).time()
    return current_time >= time(4, 0) #TODO CAMBIAR JEJEJE

def check_intro_time(hour_str: str) -> bool:
    """Devuelve True si ya llegó o superó la hora pautada de la intro."""
    try:
        scheduled = time.fromisoformat(hour_str)
        return datetime.now(ARG_TZ).time() >= scheduled
    except Exception:
        return False

def check_today_occupied(days): # Devuelve la información de la introducción o None si no está registrada
    if not days:
        return None
    today = datetime.now(ARG_TZ).date()
    for day in days:
        if date.fromisoformat(day["date"]) == today:
            return day if day["hour"] and day["instructor_id"] else None
    return None
    
def check_today_announced(days) -> bool: # Devuelve True o False si ya se hizo la intro de hoy
    today = datetime.now(ARG_TZ).date()
    for day in days:
        if date.fromisoformat(day["date"]) == today:
            return day["announced"] == 1
    return False
            
def set_today_announced(message_id, day): # Permite setear como completada la intro de hoy, y guardar el id del mensaje de anuncio
    with db.get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE week_introductions
            SET announced = 1, message_id = ?
            WHERE id = ?
            """, (message_id, day,)
        )

def check_last_day(id) -> bool: # Checkea si el día es el último de la semana
    with db.get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id
            FROM week_introductions
            WHERE date > (SELECT date FROM week_introductions WHERE id = ?)
            """, (id,)
        )
        row = cursor.fetchone()
        if not row:
            return True
        else: 
            return False

#
# BUTTON / VIEW PARA ASISTENCIA
# Usa DynamicItem para sobrevivir reinicios del bot
#

class ConfirmAssistanceButton(discord.ui.DynamicItem[discord.ui.Button], template=r'attendance:(?P<id>[0-9]+)'):
    def __init__(self, intro_id: int):
        self.intro_id: int = intro_id
        super().__init__(
            discord.ui.Button(
                label="Confirmar asistencia",
                emoji="✅",
                style=discord.ButtonStyle.success,
                custom_id=f"attendance:{intro_id}",
            )
        )

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Button, match: re.Match[str], /):
        intro_id = int(match["id"])
        return cls(intro_id)

    async def callback(self, interaction: discord.Interaction):
        try:
            already_assisted = db.toggle_attendance(interaction.user.id, self.intro_id)
            if already_assisted:
                await interaction.response.send_message("`❌` Cancelaste tu asistencia a la introducción de hoy", ephemeral=True)
            else:
                await interaction.response.send_message("`✅` Confirmaste la asistencia para la introducción de hoy", ephemeral=True)
        except ValueError as e:
            await interaction.response.send_message(f"`❌` {str(e)}", ephemeral=True)


class ConfirmAssistance(discord.ui.View):
    def __init__(self, intro_id):
        super().__init__(timeout=None)
        self.intro_id = intro_id
        self.add_item(ConfirmAssistanceButton(intro_id))