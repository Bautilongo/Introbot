from aiohttp import web
import asyncio
from typing import Optional
import discord
from discord import app_commands
from discord.ext import tasks, commands
from discord.ui import Button, View, Modal, TextInput
from config import TOKEN
import requests
import re
import os
import json
import pytz
from datetime import datetime, timedelta, timezone
from bot.db import get_orales, set_orales
from bot.commands.orales import get_orales_command
from bot.commands.counts import setup_listeners

argentina_tz = pytz.timezone('America/Argentina/Buenos_Aires')
today = datetime.now(argentina_tz).date()

MY_GUILD = discord.Object(id=1066530216660439121)

intents = discord.Intents.default()
intents.messages = True
intents.guilds = True
intents.message_content = True
intents.voice_states = True
intents.members = True

class MyClient(discord.Client):
    def __init__(self, *, intents: discord.Intents):
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)

    async def setup_hook(self):
        # Registrás comandos de forma explícita para el guild
        self.tree.add_command(get_orales_command(), guild=MY_GUILD)
        setup_listeners(self)  # <--- esto registra el on_message
        
        # Sincronización rápida solo para tu servidor de desarrollo
        await self.tree.sync(guild=MY_GUILD)
                
client = MyClient(intents=intents)
API_KEY = os.getenv('STEAM_API_KEY', 'B82F8B3CEF1C1054E7B3BDC5936B1753')
# 1194118121720660038

@client.event
async def on_ready():
    print(f"Bot conectado como {client.user}")
    heartbeat_check.start()

@tasks.loop(minutes=5)
async def heartbeat_check():
    try:
        await client.wait_until_ready()
        guild = discord.utils.get(client.guilds, id=1329161747692781659)
        channel = discord.utils.get(guild.text_channels, id=1339679314219630703)
        if channel:
            await channel.send("💗")
            print(f"Heartbeat enviado")
    except Exception as e:
        print(f"Error en heartbeat: {e}")

def steam_url_to_hex(steam_url: str) -> Optional[str]:
    steam_url = steam_url.strip().split('?')[0].rstrip('/')
    match = re.search(r'https:\/\/steamcommunity\.com\/(profiles|id)\/([\w\d]+)', steam_url)
    if not match:
        return None
    url_type, identifier = match.groups()
    if url_type == "profiles":
        return convert_steam_id_to_hex(identifier)
    elif url_type == "id":
        steam_id = get_steam_id_from_vanity(identifier)
        return convert_steam_id_to_hex(steam_id) if steam_id else None
    return None

def convert_steam_id_to_hex(steam_id: str) -> Optional[str]:
    digits = re.findall(r'\d+', steam_id)
    return hex(int(digits[0]))[2:].lower() if digits else None

def get_steam_id_from_vanity(vanity_url: str) -> Optional[str]:
    url = f'https://api.steampowered.com/ISteamUser/ResolveVanityURL/v0001/?key={API_KEY}&vanityurl={vanity_url}'
    try:
        response = requests.get(url)
        data = response.json()
        return data.get('response', {}).get('steamid') if data.get('response', {}).get('success') == 1 else None
    except requests.RequestException as e:
        print(f"Error al obtener Steam ID: {e}")
        return None

@client.tree.command(name="steamhexes", description="Obtiene Steam Hexes de usuarios en canal de voz")
@app_commands.checks.has_permissions(kick_members=True)
async def steamhexes(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=True)
    steam_channel = discord.utils.get(interaction.guild.text_channels, id=1066538430147870841)
    target_channel = discord.utils.get(interaction.guild.text_channels, id=1181794301836001392)
    voice_channel = discord.utils.get(interaction.guild.voice_channels, id=1194118121720660038)

    if not steam_channel or not target_channel or not voice_channel:
        await interaction.followup.send("No se encontraron los canales requeridos.", ephemeral=True)
        return

    now = discord.utils.utcnow().astimezone(argentina_tz)
    messages = [m async for m in steam_channel.history(after=now - timedelta(days=7), limit=1000)]

    voice_ids = {m.id for m in voice_channel.members}
    hex_list = []
    processed = set()

    for msg in messages:
        if msg.author.id in voice_ids and msg.author.id not in processed:
            hex_id = steam_url_to_hex(msg.content.strip())
            if hex_id:
                hex_list.append(f"{msg.author.id} | <@{msg.author.id}> | steam:{hex_id}")
                processed.add(msg.author.id)

    if hex_list:
        await target_channel.send("\n".join(hex_list))
        await interaction.followup.send("Steam Hexes enviados correctamente.", ephemeral=True)
    else:
        await interaction.followup.send("No se encontraron Steam Hexes válidos.", ephemeral=True)

current_intro = None

@client.tree.command(name="intro_start", description="Inicia una nueva introducción")
@app_commands.checks.has_permissions(kick_members=True)
async def intro_start(interaction: discord.Interaction):
    global current_intro
    await interaction.response.defer(ephemeral=True)

    voice_channel = discord.utils.get(interaction.guild.voice_channels, id=1194118121720660038)
    steam_channel = discord.utils.get(interaction.guild.text_channels, id=1066538430147870841)
    role = discord.utils.get(interaction.guild.roles, id=1066896337741820015)

    if not voice_channel or not steam_channel or not role:
        await interaction.followup.send("Faltan canales o rol necesario.", ephemeral=True)
        return

    if current_intro is not None:
        await interaction.followup.send("Ya hay una introducción en curso.", ephemeral=True)
        return

    # 🚪 Cerrar el canal al rol "Introducción"
    overwrite = voice_channel.overwrites_for(role)
    estado_antes = overwrite.connect
    overwrite.connect = False
    await voice_channel.set_permissions(role, overwrite=overwrite)
    estado_despues = voice_channel.overwrites_for(role).connect
    print(f"[Intro Start] Permiso connect antes: {estado_antes}, después: {estado_despues}")

    # Avisos a miembros que no enviaron su Steam Hex
    members = {m.id: m for m in voice_channel.members if not m.bot and not m.guild_permissions.kick_members}
    now = discord.utils.utcnow().astimezone(argentina_tz)
    messages = [m async for m in steam_channel.history(after=now - timedelta(days=7))]
    senders = {m.author.id for m in messages}
    missing = [m for uid, m in members.items() if uid not in senders]

    for m in missing:
        try:
            await m.send(f"No enviaste tu Steam Hex en <#{steam_channel.id}>. Por favor, hazlo para obtener el rol al finalizar la introducción.")
        except discord.Forbidden:
            general = discord.utils.get(interaction.guild.text_channels, id=1295855970983088160)
            await general.send(f"{m.mention}, no enviaste tu Steam Hex en <#{steam_channel.id}>.")

    embed = discord.Embed(
        title="Introducción iniciada",
        description="La introducción está en curso ⏳\nEl canal fue cerrado.",
        color=discord.Color.green()
    )
    embed.set_footer(text=f"Iniciada por {interaction.user}", icon_url=interaction.user.display_avatar.url)
    msg = await interaction.channel.send(embed=embed)
    current_intro = {"message": msg, "start_time": datetime.now(timezone.utc)}

    await interaction.followup.send("Introducción iniciada y canal cerrado.", ephemeral=True)
    await client.change_presence(activity=discord.Activity(type=discord.ActivityType.listening, name=f"Introducción en {voice_channel.name}"))

@client.tree.command(name="intro_finish", description="Finaliza la introducción")
@app_commands.checks.has_permissions(kick_members=True)
async def intro_finish(interaction: discord.Interaction):
    global current_intro
    await interaction.response.defer(ephemeral=True)

    if current_intro is None:
        await interaction.followup.send("No hay introducción en curso.", ephemeral=True)
        return

    voice_channel = discord.utils.get(interaction.guild.voice_channels, id=1194118121720660038)
    role = discord.utils.get(interaction.guild.roles, id=1066896337741820015)

    if voice_channel and role:
        overwrite = voice_channel.overwrites_for(role)
        estado_antes = overwrite.connect
        overwrite.connect = True
        await voice_channel.set_permissions(role, overwrite=overwrite)
        estado_despues = voice_channel.overwrites_for(role).connect
        print(f"[Intro Finish] Permiso connect antes: {estado_antes}, después: {estado_despues}")

    end_time = datetime.utcnow().replace(tzinfo=timezone.utc)
    duration = end_time - current_intro["start_time"]
    h, rem = divmod(int(duration.total_seconds()), 3600)
    m, s = divmod(rem, 60)
    formatted = f"{h:02}:{m:02}:{s:02}"

    embed = discord.Embed(title="Introducción finalizada", color=discord.Color.red())
    embed.add_field(name="Duración", value=f"🕑 {formatted}", inline=False)
    embed.set_footer(text=f"Finalizada por {interaction.user}", icon_url=interaction.user.display_avatar.url)
    await current_intro["message"].edit(embed=embed)
    current_intro = None

    await client.change_presence(status=discord.Status.online, activity=None)
    await interaction.followup.send("Introducción finalizada y canal abierto.", ephemeral=True)

@client.tree.command(name="edit", description="Edita un mensaje y registra el cambio")
@app_commands.checks.has_permissions(kick_members=True)
async def edit(interaction: discord.Interaction, message_id: str, new_content: str):
    try:
        msg = await interaction.channel.fetch_message(int(message_id))
        if not msg:
            raise ValueError("Mensaje no encontrado")

        embed = discord.Embed(title="Edición de mensaje", color=discord.Color.blue())
        embed.add_field(name="Antes", value=msg.content or "(vacío)", inline=False)
        embed.add_field(name="Después", value=new_content, inline=False)

        button = Button(label="Confirmar edición", style=discord.ButtonStyle.green())

        async def callback(i):
            await msg.edit(content=new_content)
            await i.response.send_message("Mensaje editado correctamente.", ephemeral=True)
            owner = await client.fetch_user(837880916105232495)

            log = discord.Embed(title="Log de edición", description=f"Canal: <#{interaction.channel.id}>", color=discord.Color.green())
            log.add_field(name="Anterior", value=msg.content or "(vacío)", inline=False)
            log.add_field(name="Nuevo", value=new_content, inline=False)
            log.set_footer(text=f"{interaction.user.name} ({interaction.user.id})", icon_url=interaction.user.display_avatar.url)
            await owner.send(embed=log)

        button.callback = callback
        view = View()
        view.add_item(button)
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

    except Exception as e:
        await interaction.response.send_message(f"Error al editar el mensaje: {e}", ephemeral=True)

@client.tree.command(name="send", description="Envía un mensaje en el canal actual")
@app_commands.checks.has_permissions(kick_members=True)
async def send(interaction: discord.Interaction, mensaje: str, by: bool):
    if by == False:
        await interaction.channel.send(mensaje)
        await interaction.response.send_message("Mensaje enviado.", ephemeral=True)
    else:
        await interaction.response.send_message(mensaje)

@client.tree.command(name="clear", description="Elimina mensajes (solo admin)")
async def clear(interaction: discord.Interaction, amount: int):
    if interaction.user.id != 837880916105232495:
        await interaction.response.send_message("No tienes permiso para esto.", ephemeral=True)
        return

    if amount <= 0:
        await interaction.response.send_message("Cantidad inválida.", ephemeral=True)
        return

    deleted = await interaction.channel.purge(limit=amount)
    embed = discord.Embed(title="Limpieza de mensajes", description=f"{len(deleted)} mensajes eliminados.", color=discord.Color.red())
    await interaction.response.send_message(embed=embed, ephemeral=True)


@client.tree.command(name="ping", description="Muestra la latencia del bot")
async def ping(interaction: discord.Interaction):
    await interaction.response.defer(thinking=True, ephemeral=True)

    latency_ws = round(client.latency * 1000)  # WebSocket latency in ms
    now = datetime.now(timezone.utc)
    message = await interaction.followup.send("Calculando latencia...", ephemeral=True)
    latency_api = round((message.created_at - now).total_seconds() * 1000)

    embed = discord.Embed(
        title="🏓 Pong!",
        description="Aquí tienes la latencia del bot:",
        color=discord.Color.green()
    )
    embed.add_field(name="📡 WebSocket", value=f"`{latency_ws}ms`", inline=True)
    embed.add_field(name="⚡ API", value=f"`{latency_api}ms`", inline=True)
    embed.set_footer(text="Ping ejecutado por " + interaction.user.display_name, icon_url=interaction.user.display_avatar.url)

    await message.edit(content=None, embed=embed)

@client.tree.command()
async def steamhex(interaction: discord.Interaction, steam_url: str):
    """Convierte un Steam URL a Steam Hex"""
    await interaction.response.defer(ephemeral=True)
    hex_id = steam_url_to_hex(steam_url)
    if hex_id:
        embed = discord.Embed(title="Conversión a Steam Hex", description=f"", color=discord.Color.dark_grey())
        embed.add_field(name="Steam URL", value=f"```{steam_url}```", inline=False)
        embed.add_field(name="Steam Hex", value=f"```steam:{hex_id}```", inline=False)
        await interaction.followup.send(embed=embed)
    else:
        await interaction.followup.send("URL inválida. Asegúrate de que sea un perfil o ID de Steam.", ephemeral=True)

@client.tree.context_menu(name="Ver Steam Hex")
async def ver_steam_hex(interaction: discord.Interaction, usuario: discord.User):
    await interaction.response.defer(ephemeral=True)

    steam_channel = discord.utils.get(interaction.guild.text_channels, id=1066538430147870841)  # Canal de Steam Hexes

    if not steam_channel:
        await interaction.followup.send("❌ Canal de Steam Hexes no encontrado.", ephemeral=True)
        return

    # Buscar mensajes de los últimos 7 días
    now = discord.utils.utcnow().astimezone(argentina_tz)
    messages = [m async for m in steam_channel.history(after=now - timedelta(days=7), limit=1000)]

    # Buscar el más reciente del usuario
    for msg in messages:
        if msg.author.id == usuario.id:
            hex_id = steam_url_to_hex(msg.content.strip())
            if hex_id:
                embed = discord.Embed(title="🔍 Steam Hex encontrado", color=discord.Color.green())
                embed.add_field(name="Usuario", value=f"{usuario.mention}", inline=False)
                embed.add_field(name="Steam URL", value=f"```{msg.content.strip()}```", inline=False)
                embed.add_field(name="Steam Hex", value=f"```steam:{hex_id}```", inline=False)
                await interaction.followup.send(embed=embed)
                return

    await interaction.followup.send("❌ No se encontró Steam Hex reciente para ese usuario.", ephemeral=True)


@client.tree.command(name="sync")
@app_commands.checks.has_permissions(kick_members=True)
async def sync_orales(interaction: discord.Interaction):
    if interaction.user.id != 837880916105232495:
        await interaction.response.send_message("❌ No tienes permiso para usar este comando.", ephemeral=True)
        return

    await interaction.response.defer(ephemeral=True)

    canales_orales = [1066538858533105684, 1066538879294914560]
    canal_log = discord.utils.get(interaction.guild.text_channels, id=1277766059788603432)

    if not canal_log:
        await interaction.followup.send("No se encontró el canal de log.", ephemeral=True)
        return

    hoy = str(datetime.now(argentina_tz).date())
    nuevos_contadores = {}

    for canal_id in canales_orales:
        canal = discord.utils.get(interaction.guild.text_channels, id=canal_id)
        if not canal:
            continue

        mensajes = [m async for m in canal.history(after=datetime.now(argentina_tz).replace(hour=0, minute=0, second=0, microsecond=0), limit=1000)]

        for msg in mensajes:
            if msg.author.bot:
                continue
            uid = str(msg.author.id)
            nuevos_contadores.setdefault(uid, 0)
            nuevos_contadores[uid] += 1

    # Aplicar los recuentos al JSON
    for uid, count in nuevos_contadores.items():
        message_counts.setdefault(uid, {})[hoy] = count

    save_message_counts(message_counts)

    # Actualizar los mensajes en el canal log
    for uid, count in nuevos_contadores.items():
        actualizado = False
        async for msg in canal_log.history(limit=100):
            if (
                msg.author == client.user and
                f"Orales corregidos de <@{uid}>" in msg.content and
                msg.created_at.astimezone(argentina_tz).date() == datetime.now(argentina_tz).date()
            ):
                await msg.edit(content=f"Orales corregidos de <@{uid}>: {count}")
                actualizado = True
                break
        if not actualizado:
            await canal_log.send(f"Orales corregidos de <@{uid}>: {count}")

    await interaction.followup.send(f"✅ Orales sincronizados correctamente para hoy ({hoy}).", ephemeral=True)


client.run(TOKEN)