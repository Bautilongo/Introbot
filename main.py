# === Importo lo necesario para el bot ===
import os
import pytz
import discord
import sys
from dotenv import load_dotenv
import requests
from datetime import datetime, timedelta, timezone
from typing import Optional
from discord import app_commands
from discord.ext import tasks

# === cargar las variables de entorno ===
# si alguna es falsy, se termina el script

load_dotenv()

TOKEN = os.getenv("TOKEN")
GUILD_ID = os.getenv("GUILD_ID")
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
from bot.db import get_daily_count, set_daily_count  # funciones para manejar la base de datos sqlite3
from bot.commands.orales import get_orales_command, get_aprobar_oral_command, get_desaprobar_oral_command, get_opos_command  # incluye el /orales, /sync y /aprobar_oral
from bot.commands.intro import get_intro_commands  # comandos intro_start / intro_finish
from bot.commands.steam import get_steam_commands  # comandos relacionados a Steam Hex
from bot.commands.util import get_util_commands  # comandos varios: /edit, /ping, etc.

# === Configuración de zona horaria ===
# Necesario para que todo use hora de Argentina (evito errores de UTC)
argentina_tz = pytz.timezone('America/Argentina/Buenos_Aires')

# === ID del servidor de Discord ===
# Para que los comandos se registren solamente en el servidor
GUILD = discord.Object(id=GUILD_ID)

# === Configuración de INTENTS ===
# Todos estos intents tienen que estar habilitados para la aplicaión en dev portal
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

    async def setup_hook(self):
        # Registro comandos y listeners

        # Comando de orales (individual)
        self.tree.add_command(get_orales_command(), guild=GUILD)

        # Modularizados: intro, steam, util
        for cmd in get_intro_commands(self):
            self.tree.add_command(cmd, guild=GUILD)

        for cmd in get_steam_commands():
            self.tree.add_command(cmd, guild=GUILD)

        for cmd in get_util_commands(self):
            self.tree.add_command(cmd, guild=GUILD)

        # Comando para aprobar oral
        self.tree.add_command(get_aprobar_oral_command(), guild=GUILD)
        self.tree.add_command(get_desaprobar_oral_command(), guild=GUILD)
        self.tree.add_command(get_opos_command(), guild=GUILD)

        # Sincronizo comandos con Discord
        await self.tree.sync(guild=GUILD)

# === Instancia del bot ===
client = MyClient(intents=intents)

# === Evento on_ready ===
# Solo se ejecuta cuando el bot termina de conectarse
@client.event
async def on_ready():
    print(f"✅ Bot conectado como {client.user}")
    heartbeat_check.start()  # arrancar el loop del heartbeat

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

# === Inicio del bot ===
# Usa la variable de entorno que se guardó en la variable TOKEN
client.run(TOKEN)
