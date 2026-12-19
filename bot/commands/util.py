# === Imports de Discord ===
from discord import app_commands, Interaction, ButtonStyle
from discord.ui import Button, View
import discord
from datetime import datetime, timezone
from dotenv import load_dotenv
import os

from util.update import update_users_db

load_dotenv()
GUILD_ID = int(os.getenv("GUILD_ID"))
INSTRUCTOR_ROLE_ID = int(os.getenv("INSTRUCTOR_ROLE_ID"))

from ..db import register_instructor, unregister_instructor


# === Devuelvo los comandos utilitarios del bot: edit, send, clear, ping ===
def get_util_commands(client: discord.Client, guild_id: int):

    # ============================
    # /clear
    # Borra mensajes del canal (solo el dueño del bot puede hacerlo)
    # ============================
    @app_commands.command(name="clear", description="Elimina mensajes (solo admin)")
    async def clear(interaction: Interaction, amount: int):
        if interaction.user.id != 837880916105232495: # ID del único usuario que puede usar el comando
            await interaction.response.send_message("No tienes permiso para esto.", ephemeral=True)
            return
        if amount <= 0: # el numero de mensajes debe ser positivo
            await interaction.response.send_message("Cantidad inválida.", ephemeral=True)
            return

        # Borro los mensajes
        deleted = await interaction.channel.purge(limit=amount)
        embed = discord.Embed(
            title="Limpieza de mensajes",
            description=f"{len(deleted)} mensajes eliminados.",
            color=discord.Color.red()
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    # ============================
    # /ping
    # Muestra latencia de WebSocket y de respuesta del API
    # ============================
    @app_commands.command(name="ping", description="Muestra la latencia del bot")
    @app_commands.checks.has_permissions(kick_members=True)  # Solo administradores pueden usarlo
    async def ping(interaction: Interaction):
        await interaction.response.defer(thinking=True, ephemeral=True)

        latency_ws = round(client.latency * 1000)  # Latencia del WebSocket
        now = datetime.now(timezone.utc)

        # Medir latencia del API Discord
        message = await interaction.followup.send("Calculando latencia...", ephemeral=True)
        latency_api = round((message.created_at - now).total_seconds() * 1000)

        # Embed con ambas métricas
        embed = discord.Embed(
            title="🏓 Pong!",
            description="Aquí tienes la latencia del bot:",
            color=discord.Color.green()
        )
        embed.add_field(name="📡 WebSocket", value=f"`{latency_ws}ms`", inline=True)
        embed.add_field(name="⚡ API", value=f"`{latency_api}ms`", inline=True)
        embed.set_footer(text="Ping ejecutado por " + interaction.user.display_name, icon_url=interaction.user.display_avatar.url)

        await message.edit(content=None, embed=embed)

    @app_commands.command(name="register_instructor", description="Te permite registrar un nuevo instructor")
    @app_commands.checks.has_permissions(ban_members=True)
    @app_commands.describe(user="Discord ID del instructor a registrar", minimum="Mínimo semanal que tendrá")
    async def register(interaction: Interaction, user: discord.User, minimum: int):
        await interaction.response.defer(thinking=True, ephemeral=True)
        if not user:
            await interaction.followup.send("`❌` Debes seleccionar un usuario válido.")
            return

        try:
            member = await interaction.guild.fetch_member(user.id)
        except Exception as e:
            await interaction.followup.send("`❌` Ese usuario no está en el servidor.")
            return

        role = discord.utils.get(interaction.guild.roles, id=INSTRUCTOR_ROLE_ID)
        exists = None
        try:
            exists = register_instructor(member.id, minimum, member.name)
        except ValueError as e:
            await interaction.followup.send(f"`❌` No se pudo registrar: {e}")
            return

        try:
            await member.add_roles(role)
        except Exception as e:
            # Si falla agregar rol, borramos de la DB para no quedar inconsistente
            unregister_instructor(member.id)
            await interaction.followup.send(f"`❌` Error al asignar el rol: {e}")
            return
        if exists == 1: # 0 = no existía, 1 = ya existía pero se updateó
            await interaction.followup.send("`✅` Instructor actualizado correctamente.")
        else:
            await interaction.followup.send("`✅` Instructor registrado correctamente.")

    @app_commands.command(name="unregister_instructor", description="Te permite eliminar un instructor")
    @app_commands.checks.has_permissions(ban_members=True)
    @app_commands.describe(member="Discord ID del instructor a eliminar")
    async def unregister(interaction: Interaction, member: discord.Member):
        await interaction.response.defer()
        exists = None
        try: 
            exists = unregister_instructor(member.id)
        except Exception as e:
            await interaction.followup.send(f"`❌` No se pudo eliminar: {e}", ephemeral=True)
        if exists == 1:
            await interaction.followup.send(f"`✅` Instructor eliminado correctamente", ephemeral=True)
        else:
            await interaction.followup.send(f"`❌` {member.mention} no es un instructor", ephemeral=True)

    @app_commands.command(name="update_users", description="Actualiza los usuarios en la base de datos")
    @app_commands.checks.has_permissions(administrator=True)
    async def update_users_command(interaction: discord.Interaction):
        await interaction.response.send_message('`⌛` Actualizando usuarios, puede tomar unos segundos...', ephemeral=True)
        await update_users_db(client, guild_id)
        await interaction.followup.send("`✅` Usuarios actualizados exitosamente", ephemeral=True)

    # Devuelvo todos los comandos de este módulo
    return [clear, ping, register, unregister, update_users_command]