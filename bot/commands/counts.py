from datetime import datetime
import discord
import pytz
from bot.db import get_orales, set_orales

argentina_tz = pytz.timezone('America/Argentina/Buenos_Aires')

def setup_listeners(client: discord.Client):
    @client.event
    async def on_message(message: discord.Message):
        if message.author.bot:
            return

        canales_orales = [1066538858533105684, 1066538879294914560]
        canal_log = discord.utils.get(message.guild.text_channels, id=1277766059788603432)

        if message.channel.id not in canales_orales or not canal_log:
            return

        user_id = message.author.id
        hoy = str(datetime.now(argentina_tz).date())

        cantidad_actual = get_orales(user_id, hoy)
        nueva_cantidad = cantidad_actual + 1
        set_orales(user_id, nueva_cantidad, hoy)

        # Buscar mensaje existente para editar
        async for msg in canal_log.history(limit=100):
            if (
                msg.author == client.user and
                f"Orales corregidos de <@{user_id}>" in msg.content and
                msg.created_at.astimezone(argentina_tz).date() == datetime.now(argentina_tz).date()
            ):
                await msg.edit(content=f"Orales corregidos de <@{user_id}>: {nueva_cantidad}")
                break
        else:
            await canal_log.send(f"Orales corregidos de <@{user_id}>: {nueva_cantidad}")
