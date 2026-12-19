# === Importo lo necesario para el bot ===
import os
from zoneinfo import ZoneInfo
import discord
import sys
from dotenv import load_dotenv
import requests
from datetime import datetime, timedelta, timezone, date, time
import asyncio
import inspect
from zoneinfo import ZoneInfo
from typing import Optional
import asyncio
from discord import app_commands
from discord.ext import tasks
# === cargar las variables de entorno ===
# si alguna es falsy, se termina el script

loaded = load_dotenv(override=True)
if loaded is False:
    sys.exit('Error: No se pudo cargar el archivo .env. Asegúrate de que exista y tenga las variables necesarias.')

TOKEN = str(os.getenv("TOKEN"))
GUILD_ID = int(os.getenv("GUILD_ID"))
HEARTBEAT_GUILD_ID = int(os.getenv("HEARTBEAT_GUILD_ID"))
HEARTBEAT_CHANNEL_ID = int(os.getenv("HEARTBEAT_CHANNEL_ID"))

missing = []

for name, value in [("DISCORD_TOKEN", TOKEN), ("GUILD_ID", GUILD_ID), ("HEARTBEAT_GUILD_ID", HEARTBEAT_GUILD_ID), ("HEARTBEAT_CHANNEL_ID", HEARTBEAT_CHANNEL_ID)]:
    if not value:
        missing.append(name)

if missing:
    print(f"⚠️ No se encontraron las siguientes variables de entorno: {', '.join(missing)}")
    sys.exit(1)

# === Módulos del proyecto ===
from bot import db  # funciones para manejar la base de datos sqlite3
from bot.commands.orales import get_orales_commands
from bot.commands.intro import get_intro_commands  # comandos intro_start / intro_finish
from bot.commands.steam import get_steam_commands  # comandos relacionados a Steam Hex
from bot.commands.util import get_util_commands  # comandos varios: /edit, /ping, etc.
from bot.events.intro import setup_intro_event, ConfirmAssistanceButton
from bot.events.date import setup_date_event
from bot.events.week import setup_close_event
from bot.events.week import IntroClaimView

from util.retry import run_with_retry

# === Configuración de zona horaria ===
# Necesario para que todo use hora de Argentina (evito errores de UTC)
argentina_tz = ZoneInfo('America/Argentina/Buenos_Aires')

# === ID del servidor de Discord ===
# Para que los comandos se registren solamente en el servidor
GUILD = discord.Object(id=GUILD_ID)

# === Configuración de INTENTS ===
# Todos estos intents tienen que estar habilitados para la aplicación en dev portal
intents = discord.Intents.default()
intents.messages = True
intents.guilds = True
intents.message_content = True
intents.voice_states = True
intents.members = True

# === Clase principal del bot ===
# Esta clase extiende Client para poder usar comandos slash
class MyClient(discord.Client):
    def __init__(self, *, intents: discord.Intents):
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)  # árbol de comandos slash
        self.tree.on_error = self.on_app_command_error  # manejar errores globales de comandos slash

    async def on_app_command_error(self, interaction, error):
            if isinstance(error, app_commands.MissingPermissions):
                msg = "`⛔` No tenés permisos para usar este comando!"
            else:
                msg = "`❌` Ocurrió un error"
                print(error)

            if not interaction.response.is_done():
                await interaction.response.send_message(msg, ephemeral=True)
            else:
                await interaction.followup.send(msg, ephemeral=True)

    async def setup_hook(self):

        # Registrar comandos
        for cmd in get_orales_commands():
            self.tree.add_command(cmd, guild=GUILD)

        for cmd in get_intro_commands(self):
            self.tree.add_command(cmd, guild=GUILD)

        for cmd in get_steam_commands():
            self.tree.add_command(cmd, guild=GUILD)

        for cmd in get_util_commands(self):
            self.tree.add_command(cmd, guild=GUILD)

        # Reconstruir panel persistente
        week = db.get_current_week()

        if week:
            start_date = date.fromisoformat(week["date_start"])
            end_date = date.fromisoformat(week["date_end"])
            message_id = week["message_id"]


            view = IntroClaimView(start_date, end_date, self)
            self.add_view(view, message_id=message_id)

        # Registrar items dinámicos persistentes (sobreviven reinicios)
        self.add_dynamic_items(ConfirmAssistanceButton)

# === Instancia del bot ===
client = MyClient(intents=intents)

# === Evento on_ready ===
# Solo se ejecuta cuando el bot termina de conectarse
@client.event
async def on_ready():
    print(f"✅ Bot conectado como {client.user}")
    heartbeat_check.start()  # arrancar el loop del heartbeat
    update_users_db.start()
    setup_intro_event(client)
    setup_date_event(client)
    setup_close_event(client)

# === Heartbeat loop ===
# Envia 💗 cada 5 minutos en un canal para que no timeoutee la API de discord
@tasks.loop(minutes=5)
async def heartbeat_check():
    try:
        await client.wait_until_ready()
        guild = discord.utils.get(client.guilds, id=HEARTBEAT_GUILD_ID)  # otro servidor para que no moleste en el servidor principal
        channel = discord.utils.get(guild.text_channels, id=HEARTBEAT_CHANNEL_ID)
        if channel:
            await channel.send("💗")
            print("Heartbeat enviado")
        else: 
            print("No se encontró el canal de heartbeat")
    except Exception as e:
        print(f"Error en heartbeat: {e}")

@client.tree.command(name="sync", description="Sync")
@app_commands.check(lambda interaction: interaction.client.is_owner(interaction.user))
async def sync(interaction: discord.Interaction):
    await client.tree.sync(guild=GUILD)
    await interaction.response.send_message("✅ Comandos sincronizados", ephemeral=True)
    
@client.tree.command(name="update_users", description="Actualiza los usuarios en la base de datos")
@app_commands.check(lambda interaction: interaction.client.is_owner(interaction.user))
async def update_users_command(interaction: discord.Interaction):
    await update_users_db()
    await interaction.response.send_message("✅ Usuarios actualizados", ephemeral=True)

@tasks.loop(minutes=60)
async def update_users():
    await update_users_db()

async def update_users_db():
    db_users = db.get_users()   # usuarios existentes en DB
    updated_users = []          # lista nueva
    guild = await client.fetch_guild(GUILD_ID)

    actions = [guild.get_member, guild.fetch_member, client.get_user, client.fetch_user]

    for u in db_users:
        uid = u["id"]
        user = None

        for action in actions:
            try:
                if inspect.iscoroutinefunction(action):
                    user = await run_with_retry(action, uid)
                else:
                    user = action(uid)

            except discord.NotFound:
                continue
            except discord.DiscordServerError:
                continue  # si falla incluso con retry, probar siguiente método

            if user:
                break

        if user:
            updated_users.append({
                "id": user.id,
                "username": user.display_name,
                "avatar": user.display_avatar.url
            })

    print("updateando...")
    db.update_users(updated_users)
    db.update_instructors()

# === Inicio del bot ===
# Usa la variable de entorno que se guardó en la variable TOKEN
client.run(TOKEN)