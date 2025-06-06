from discord import app_commands, Interaction
import discord
from datetime import datetime, timezone, timedelta

argentina_tz = discord.utils.utcnow().astimezone().tzinfo
current_intro = None

def get_intro_commands(client: discord.Client):
    global current_intro

    @app_commands.command(name="intro_start", description="Inicia una nueva introducción")
    @app_commands.checks.has_permissions(kick_members=True)
    async def intro_start(interaction: Interaction):
        nonlocal current_intro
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

        overwrite = voice_channel.overwrites_for(role)
        overwrite.connect = False
        await voice_channel.set_permissions(role, overwrite=overwrite)

        members = {m.id: m for m in voice_channel.members if not m.bot and not m.guild_permissions.kick_members}
        now = discord.utils.utcnow().astimezone(argentina_tz)
        messages = [m async for m in steam_channel.history(after=now - timedelta(days=7))]
        senders = {m.author.id for m in messages}
        missing = [m for uid, m in members.items() if uid not in senders]

        for m in missing:
            try:
                await m.send(f"No enviaste tu Steam Hex en <#{steam_channel.id}>.")
            except discord.Forbidden:
                general = discord.utils.get(interaction.guild.text_channels, id=1295855970983088160)
                await general.send(f"{m.mention}, no enviaste tu Steam Hex en <#{steam_channel.id}>.")

        embed = discord.Embed(title="Introducción iniciada", description="La introducción está en curso ⏳", color=discord.Color.green())
        embed.set_footer(text=f"Iniciada por {interaction.user}", icon_url=interaction.user.display_avatar.url)
        msg = await interaction.channel.send(embed=embed)
        current_intro = {"message": msg, "start_time": datetime.now(timezone.utc)}

        await interaction.followup.send("Introducción iniciada y canal cerrado.", ephemeral=True)
        await client.change_presence(activity=discord.Activity(type=discord.ActivityType.listening, name=f"Introducción en {voice_channel.name}"))

    @app_commands.command(name="intro_finish", description="Finaliza la introducción")
    @app_commands.checks.has_permissions(kick_members=True)
    async def intro_finish(interaction: Interaction):
        nonlocal current_intro
        await interaction.response.defer(ephemeral=True)

        if current_intro is None:
            await interaction.followup.send("No hay introducción en curso.", ephemeral=True)
            return

        voice_channel = discord.utils.get(interaction.guild.voice_channels, id=1194118121720660038)
        role = discord.utils.get(interaction.guild.roles, id=1066896337741820015)

        overwrite = voice_channel.overwrites_for(role)
        overwrite.connect = True
        await voice_channel.set_permissions(role, overwrite=overwrite)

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

        await interaction.followup.send("Introducción finalizada y canal abierto.", ephemeral=True)
        await client.change_presence(status=discord.Status.online, activity=None)

    return [intro_start, intro_finish]
