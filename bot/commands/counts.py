# === Imports necesarios ===
from datetime import datetime
import discord
import pytz
from bot.db import get_orales, set_orales  # funciones de acceso a MySQL

# === Zona horaria Argentina ===
argentina_tz = pytz.timezone('America/Argentina/Buenos_Aires')

# ========================================
# setup_listeners(client)
# Registra el evento on_message para contar orales automáticamente
# ========================================
def setup_listeners(client: discord.Client):
    @client.event
    async def on_message(message: discord.Message):
        # Ignoro mensajes de bots (incluyendo este bot)
        if message.author.bot:
            return

        # Canales donde se registran orales automáticamente
        canales_orales = [1329681531626852364, 1329681543156994130]

        # Canal donde se loguea la cantidad corregida por día
        canal_log = discord.utils.get(message.guild.text_channels, id=1329681518792278037)

        # Si no es un canal de orales o no existe canal de log, salgo
        if message.channel.id not in canales_orales or not canal_log:
            return

        # Datos del mensaje
        user_id = message.author.id
        hoy = str(datetime.now(argentina_tz).date())  # fecha actual en ARG

        # Leo la cantidad actual desde la base y la actualizo
        cantidad_actual = get_orales(user_id, hoy)
        nueva_cantidad = cantidad_actual + 1
        set_orales(user_id, nueva_cantidad, hoy)

        # Recorro el historial del canal de log buscando si ya hay un mensaje para hoy
        async for msg in canal_log.history(limit=100):
            if (
                msg.author == client.user and
                f"Orales corregidos de <@{user_id}>" in msg.content and
                msg.created_at.astimezone(argentina_tz).date() == datetime.now(argentina_tz).date()
            ):
                # Si ya existe, lo edito con la nueva cantidad
                await msg.edit(content=f"Orales corregidos de <@{user_id}>: {nueva_cantidad}")
                break
        else:
            # Si no existía mensaje, mando uno nuevo
            await canal_log.send(f"Orales corregidos de <@{user_id}>: {nueva_cantidad}")
