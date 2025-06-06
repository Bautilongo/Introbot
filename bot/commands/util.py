from discord import app_commands, Interaction, ButtonStyle
from discord.ui import Button, View
import discord
from datetime import datetime, timezone

def get_util_commands(client: discord.Client):
    @app_commands.command(name="edit", description="Edita un mensaje y registra el cambio")
    @app_commands.checks.has_permissions(kick_members=True)
    async def edit(interaction: Interaction, message_id: str, new_content: str):
        try:
            msg = await interaction.channel.fetch_message(int(message_id))
            if not msg:
                raise ValueError("Mensaje no encontrado")
            embed = discord.Embed(title="Edición de mensaje", color=discord.Color.blue())
            embed.add_field(name="Antes", value=msg.content or "(vacío)", inline=False)
            embed.add_field(name="Después", value=new_content, inline=False)
            button = Button(label="Confirmar edición", style=ButtonStyle.green())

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

    @app_commands.command(name="send", description="Envía un mensaje en el canal actual")
    @app_commands.checks.has_permissions(kick_members=True)
    async def send(interaction: Interaction, mensaje: str, by: bool):
        if by is False:
            await interaction.channel.send(mensaje)
            await interaction.response.send_message("Mensaje enviado.", ephemeral=True)
        else:
            await interaction.response.send_message(mensaje)

    @app_commands.command(name="clear", description="Elimina mensajes (solo admin)")
    async def clear(interaction: Interaction, amount: int):
        if interaction.user.id != 837880916105232495:
            await interaction.response.send_message("No tienes permiso para esto.", ephemeral=True)
            return
        if amount <= 0:
            await interaction.response.send_message("Cantidad inválida.", ephemeral=True)
            return
        deleted = await interaction.channel.purge(limit=amount)
        embed = discord.Embed(title="Limpieza de mensajes", description=f"{len(deleted)} mensajes eliminados.", color=discord.Color.red())
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="ping", description="Muestra la latencia del bot")
    async def ping(interaction: Interaction):
        await interaction.response.defer(thinking=True, ephemeral=True)
        latency_ws = round(client.latency * 1000)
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

    return [edit, send, clear, ping]
