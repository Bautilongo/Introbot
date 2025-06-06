# === Imports de Discord ===
from discord import app_commands, Interaction, ButtonStyle
from discord.ui import Button, View
import discord
from datetime import datetime, timezone

# === Devuelvo los comandos utilitarios del bot: edit, send, clear, ping ===
def get_util_commands(client: discord.Client):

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
    @app_commands.checks.has_permissions(administrator=True)  # Solo administradores pueden usarlo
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

    # Devuelvo todos los comandos de este módulo
    return [edit, send, clear, ping]
