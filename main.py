# === Importo lo necesario para el bot ===
import os
import pytz
import discord
import requests
from datetime import datetime, timedelta, timezone
from typing import Optional
from discord import app_commands
from discord.ext import tasks

# === Módulos del proyecto ===
from config import TOKEN  # token del bot guardado como string en una variable llamada TOKEN (mejor manejarlo con .env)
from bot.db import get_orales, set_orales  # funciones para manejar la base de datos MySQL
from bot.commands.orales import get_orales_command, get_sync_command, get_aprobar_oral_command, get_desaprobar_oral_command  # incluye el /orales, /sync y /aprobar_oral
from bot.commands.intro import get_intro_commands  # comandos intro_start / intro_finish
from bot.commands.steam import get_steam_commands  # comandos relacionados a Steam Hex
from bot.commands.util import get_util_commands  # comandos varios: /edit, /ping, etc.

# === Configuración de zona horaria ===
# Necesario para que todo use hora de Argentina (evito errores de UTC)
argentina_tz = pytz.timezone('America/Argentina/Buenos_Aires')

# === ID de mi servidor de Discord ===
# Lo uso para registrar comandos solo en mi servidor (más rápido para testear)
MY_GUILD = discord.Object(id=1329161747692781659)

# === Configuración de INTENTS ===
# Activo todo lo que necesito (mensajes, miembros, voz, etc.)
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
        self.tree.add_command(get_orales_command(), guild=MY_GUILD)

        # Modularizados: intro, steam, util
        for cmd in get_intro_commands(self):
            self.tree.add_command(cmd, guild=MY_GUILD)

        for cmd in get_steam_commands():
            self.tree.add_command(cmd, guild=MY_GUILD)

        for cmd in get_util_commands(self):
            self.tree.add_command(cmd, guild=MY_GUILD)

        # Comando para aprobar oral
        self.tree.add_command(get_aprobar_oral_command(), guild=MY_GUILD)
        self.tree.add_command(get_desaprobar_oral_command(), guild=MY_GUILD)

        self.tree.add_command(get_sync_command(), guild=MY_GUILD)

        # Sincronizo comandos con Discord
        await self.tree.sync(guild=MY_GUILD)

# === Instancia del bot ===
client = MyClient(intents=intents)

# === Evento on_ready ===
# Solo se ejecuta cuando el bot termina de conectarse
@client.event
async def on_ready():
    print(f"✅ Bot conectado como {client.user}")
    heartbeat_check.start()  # arranco el loop del heartbeat

# === Heartbeat loop ===
# Envia 💗 cada 5 minutos en un canal para que no timeoutee la API de discord
@tasks.loop(minutes=5)
async def heartbeat_check():
    try:
        await client.wait_until_ready()
        guild = discord.utils.get(client.guilds, id=1329161747692781659)  # otro servidor (por ahora solo envío ahí)
        channel = discord.utils.get(guild.text_channels, id=1339679314219630703)
        if channel:
            await channel.send("💗")
            print("Heartbeat enviado")
    except Exception as e:
        print(f"Error en heartbeat: {e}")

# === Inicio del bot ===
# Usa el token que tengo en config.py 
client.run(TOKEN)
