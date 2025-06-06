from discord import app_commands, Interaction
import discord
from datetime import datetime, timedelta
import re
import requests
from typing import Optional

argentina_tz = discord.utils.utcnow().astimezone().tzinfo
API_KEY = "B82F8B3CEF1C1054E7B3BDC5936B1753"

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
    except:
        return None

def get_steam_commands():
    @app_commands.command(name="steamhexes", description="Obtiene Steam Hexes de usuarios en canal de voz")
    @app_commands.checks.has_permissions(kick_members=True)
    async def steamhexes(interaction: Interaction):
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

    return [steamhexes, steamhex, ver_steam_hex]
