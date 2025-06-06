# === Imports de Discord ===
from discord import app_commands, Interaction
import discord

# === Otros necesarios ===
from datetime import datetime, timedelta
import re
import requests
from typing import Optional

# === Zona horaria (agarro la del sistema con la hora local del bot) ===
argentina_tz = discord.utils.utcnow().astimezone().tzinfo

# === Steam Web API Key (personal, viene del portal de Steam Dev) ===
API_KEY = "B82F8B3CEF1C1054E7B3BDC5936B1753"  # ⚠️ Si lo hago público algún día, mover a .env

# ========================
# 🔁 steam_url_to_hex
# Convierte un URL de perfil de Steam a un Steam Hex (steam:...)
# Detecta si es tipo "id" o "profiles"
# ========================
def steam_url_to_hex(steam_url: str) -> Optional[str]:
    steam_url = steam_url.strip().split('?')[0].rstrip('/')  # limpio basura al final del link
    match = re.search(r'https:\/\/steamcommunity\.com\/(profiles|id)\/([\w\d]+)', steam_url)
    if not match:
        return None
    url_type, identifier = match.groups()
    if url_type == "profiles":
        return convert_steam_id_to_hex(identifier)  # ya es un ID numérico
    elif url_type == "id":
        steam_id = get_steam_id_from_vanity(identifier)  # necesito pedirle a la API el ID real
        return convert_steam_id_to_hex(steam_id) if steam_id else None
    return None

# ========================
# 🔁 convert_steam_id_to_hex
# Toma un Steam ID (número) y lo convierte a formato hexadecimal (steam:xxxx)
# ========================
def convert_steam_id_to_hex(steam_id: str) -> Optional[str]:
    digits = re.findall(r'\d+', steam_id)
    return hex(int(digits[0]))[2:].lower() if digits else None

# ========================
# 🔁 get_steam_id_from_vanity
# Llama a la API de Steam para convertir nombres personalizados (vanity URLs) a su Steam ID
# ========================
def get_steam_id_from_vanity(vanity_url: str) -> Optional[str]:
    url = f'https://api.steampowered.com/ISteamUser/ResolveVanityURL/v0001/?key={API_KEY}&vanityurl={vanity_url}'
    try:
        response = requests.get(url)
        data = response.json()
        return data.get('response', {}).get('steamid') if data.get('response', {}).get('success') == 1 else None
    except:
        return None  # fallback si la API falla o algo sale mal

# ========================
# get_steam_commands()
# Devuelve todos los comandos relacionados a Steam para registrarlos en el bot
# ========================
def get_steam_commands():

    # ========================
    # /steamhexes
    # Obtiene todos los Steam Hexes de los usuarios que están en un canal de voz
    # y que enviaron su Steam URL en un canal específico (dentro de los últimos 7 días)
    # ========================
    @app_commands.command(name="steamhexes", description="Obtiene Steam Hexes de usuarios en canal de voz")
    @app_commands.checks.has_permissions(kick_members=True)
    async def steamhexes(interaction: Interaction):
        await interaction.response.defer(ephemeral=True)

        # Canales específicos (IDs hardcodeados)
        steam_channel = discord.utils.get(interaction.guild.text_channels, id=1066538430147870841)
        target_channel = discord.utils.get(interaction.guild.text_channels, id=1181794301836001392)
        voice_channel = discord.utils.get(interaction.guild.voice_channels, id=1194118121720660038)

        if not steam_channel or not target_channel or not voice_channel:
            await interaction.followup.send("No se encontraron los canales requeridos.", ephemeral=True)
            return

        # Tomo los mensajes del canal de Steam en los últimos 7 días
        now = discord.utils.utcnow().astimezone(argentina_tz)
        messages = [m async for m in steam_channel.history(after=now - timedelta(days=7), limit=1000)]

        # ID de los que están conectados en voz actualmente
        voice_ids = {m.id for m in voice_channel.members}
        hex_list = []
        processed = set()

        # Filtro mensajes de esos usuarios y convierto sus URLs
        for msg in messages:
            if msg.author.id in voice_ids and msg.author.id not in processed:
                hex_id = steam_url_to_hex(msg.content.strip())
                if hex_id:
                    hex_list.append(f"{msg.author.id} | <@{msg.author.id}> | steam:{hex_id}")
                    processed.add(msg.author.id)

        # Envío resultado
        if hex_list:
            await target_channel.send("\n".join(hex_list))
            await interaction.followup.send("Steam Hexes enviados correctamente.", ephemeral=True)
        else:
            await interaction.followup.send("No se encontraron Steam Hexes válidos.", ephemeral=True)

    # ========================
    # /steamhex
    # Convierte un único Steam URL a Steam Hex (útil si el usuario lo pasa por mensaje)
    # ========================
    @app_commands.command(name="steamhex", description="Convierte Steam URL a Steam Hex")
    async def steamhex(interaction: Interaction, steam_url: str):
        await interaction.response.defer(ephemeral=True)
        hex_id = steam_url_to_hex(steam_url)
        if hex_id:
            embed = discord.Embed(title="Conversión a Steam Hex", color=discord.Color.dark_grey())
            embed.add_field(name="Steam URL", value=f"```{steam_url}```", inline=False)
            embed.add_field(name="Steam Hex", value=f"```steam:{hex_id}```", inline=False)
            await interaction.followup.send(embed=embed)
        else:
            await interaction.followup.send("URL inválida.", ephemeral=True)

    # ========================
    # Context Menu: Ver Steam Hex
    # Se puede usar haciendo clic derecho sobre un usuario -> Apps -> Ver Steam Hex
    # Busca en los últimos 7 días si esa persona envió un mensaje con su URL de Steam
    # ========================
    @app_commands.context_menu(name="Ver Steam Hex")
    async def ver_steam_hex(interaction: Interaction, usuario: discord.User):
        await interaction.response.defer(ephemeral=True)

        steam_channel = discord.utils.get(interaction.guild.text_channels, id=1066538430147870841)
        if not steam_channel:
            await interaction.followup.send("❌ Canal de Steam Hexes no encontrado.", ephemeral=True)
            return

        now = discord.utils.utcnow().astimezone(argentina_tz)
        messages = [m async for m in steam_channel.history(after=now - timedelta(days=7), limit=1000)]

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

    # Devuelvo todos los comandos para ser registrados desde main.py
    return [steamhexes, steamhex, ver_steam_hex]
