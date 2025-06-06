import os
import pytz
import discord
import requests
from datetime import datetime, timedelta, timezone
from typing import Optional
from discord import app_commands
from discord.ext import tasks

from config import TOKEN
from bot.db import get_orales, set_orales
from bot.commands.counts import setup_listeners
from bot.commands.orales import get_orales_command
from bot.commands.intro import get_intro_commands
from bot.commands.steam import get_steam_commands
from bot.commands.util import get_util_commands

# Zona horaria
argentina_tz = pytz.timezone('America/Argentina/Buenos_Aires')

# Configuración de GUILD
MY_GUILD = discord.Object(id=1066530216660439121)

# Intents
intents = discord.Intents.default()
intents.messages = True
intents.guilds = True
intents.message_content = True
intents.voice_states = True
intents.members = True

# Clase principal
class MyClient(discord.Client):
    def __init__(self, *, intents: discord.Intents):
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)

    async def setup_hook(self):
        self.tree.add_command(get_orales_command(), guild=MY_GUILD)
        setup_listeners(self)

        for cmd in get_intro_commands(self):
            self.tree.add_command(cmd, guild=MY_GUILD)

        for cmd in get_steam_commands():
            self.tree.add_command(cmd, guild=MY_GUILD)

        for cmd in get_util_commands(self):
            self.tree.add_command(cmd, guild=MY_GUILD)

        await self.tree.sync(guild=MY_GUILD)

# Crear instancia
client = MyClient(intents=intents)

# Evento: on_ready
@client.event
async def on_ready():
    print(f"✅ Bot conectado como {client.user}")
    heartbeat_check.start()

# Heartbeat loop cada 5 minutos
@tasks.loop(minutes=5)
async def heartbeat_check():
    try:
        await client.wait_until_ready()
        guild = discord.utils.get(client.guilds, id=1329161747692781659)
        channel = discord.utils.get(guild.text_channels, id=1339679314219630703)
        if channel:
            await channel.send("💗")
            print("Heartbeat enviado")
    except Exception as e:
        print(f"Error en heartbeat: {e}")

# Ejecutar bot
client.run(TOKEN)
