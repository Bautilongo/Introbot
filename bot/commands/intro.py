# === Imports necesarios ===
from discord import app_commands, Interaction
import discord
import re
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
import os
from dotenv import load_dotenv

from .. import db

load_dotenv()

INTRO_CHANNEL_ID = int(os.getenv("INTRO_CHANNEL_ID") or 0)
STEAM_CHANNEL_ID = int(os.getenv("STEAM_CHANNEL_ID") or 0)
INTRO_ROLE_ID = int(os.getenv("INTRO_ROLE_ID") or 0)
HEAD_ROLE_ID = int(os.getenv("HEAD_ROLE_ID") or 0)
INSTRUCTOR_ROLE_ID = int(os.getenv("INSTRUCTOR_ROLE_ID") or 0)


# === Configuración de zona horaria (Argentina) ===
argentina_tz = ZoneInfo("America/Argentina/Buenos_Aires")

# === Variable global para controlar si hay una intro activa ===
current_intro = None

# ================================================
# get_intro_commands
# Devuelve los comandos relacionados con introducciones:
# /intro_start y /intro_finish
# ================================================
def get_intro_commands(client: discord.Client):
    global current_intro  # Acceso a la variable global

    # ========================================
    # Botón para finalizar la intro
    # Crea un botón que ejecute /intro_finish
    # ========================================

    class IntroButton(discord.ui.DynamicItem[discord.ui.Button], template=r'user:(?P<id>[0-9]+)'):
        def __init__(self, user_id: int):
            self.user_id: int = user_id
            super().__init__(
                discord.ui.Button(
                    label="Finalizar intro",
                    style=discord.ButtonStyle.red,
                    custom_id=f"user:{user_id}",  # custom_id inicial
                    emoji="✂️",
                )
            )

        @classmethod
        async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Button, match: re.Match[str], /):
            user_id = int(match["id"])
            return cls(user_id)

        async def interaction_check(self, interaction: discord.Interaction) -> bool:
            # Solo quien inició la intro puede usar el botón
            return interaction.user.id == self.user_id

        async def callback(self, interaction: discord.Interaction):
            await finish_intro(interaction, interaction.client)


    # ========================================
    # /intro_start
    # Inicia una introducción: cierra canal, verifica hexes, cambia estado
    # ========================================
    @app_commands.command(name="intro_start", description="Inicia una nueva introducción")
    @app_commands.checks.has_permissions(kick_members=True)
    async def intro_start(interaction: Interaction):
        global current_intro
        await interaction.response.defer(ephemeral=True)

        # Obtener canales y rol necesarios
        voice_channel = discord.utils.get(interaction.guild.voice_channels, id=INTRO_CHANNEL_ID)
        steam_channel = discord.utils.get(interaction.guild.text_channels, id=STEAM_CHANNEL_ID)
        role = discord.utils.get(interaction.guild.roles, id=INTRO_ROLE_ID)

        # Verificar que todo esté configurado
        if not voice_channel or not steam_channel or not role:
            await interaction.followup.send("Faltan canales o rol necesario.", ephemeral=True)
            return

        # Evitar múltiples intros al mismo tiempo
        if current_intro is not None:
            await interaction.followup.send("Ya hay una introducción en curso.", ephemeral=True)
            return

        # Verificar si el usuario es encargado o ayudante
        today_intro = db.get_today_intro()
        if not today_intro:
            await interaction.followup.send("`❌` No hay una introducción programada para el día de hoy.", ephemeral=True)
            return

        if today_intro.get("done") == 1:
            await interaction.followup.send("`❌` La introducción de hoy ya fue realizada.", ephemeral=True)
            return

        allowed_ids = [today_intro["instructor_id"], today_intro["helper_id"]]
        if interaction.user.id not in allowed_ids:
            await interaction.followup.send("`❌` Solo el Encargado o el Ayudante de hoy pueden iniciar la introducción.", ephemeral=True)
            return

        # Verificar que la hora actual esté dentro de ±1 hora de la hora pautada
        intro_hour_str = today_intro.get("hour")
        if intro_hour_str:
            try:
                parts = intro_hour_str.split(":")
                scheduled_minutes = int(parts[0]) * 60 + int(parts[1])
                now_dt = datetime.now(argentina_tz)
                now_minutes = now_dt.hour * 60 + now_dt.minute
                if abs(now_minutes - scheduled_minutes) > 60:
                    await interaction.followup.send(
                        f"`❌` Solo podés iniciar la introducción dentro de 1 hora de la hora pautada ({intro_hour_str}).",
                        ephemeral=True
                    )
                    return
            except Exception:
                pass  # si no se puede parsear la hora, no se bloquea

        # Cerrar el canal de voz para el rol "Introducción"
        overwrite = voice_channel.overwrites_for(role)
        overwrite.connect = False
        await voice_channel.set_permissions(role, overwrite=overwrite)

        # Verificar quién no mandó Steam Hex (en los últimos 7 días)
        members = {
            m.id: m for m in voice_channel.members
            if not m.bot and not m.guild_permissions.kick_members
        }

        now = datetime.now(argentina_tz)
        messages = [m async for m in steam_channel.history(after=now - timedelta(days=7))]
        senders = {m.author.id for m in messages}
        missing = [m for uid, m in members.items() if uid not in senders]

        # Avisar por DM o en general a los que faltan
        for m in missing:
            try:
                await m.send(f"No enviaste tu Steam Hex en <#{steam_channel.id}>.")
            except discord.Forbidden:
                general = discord.utils.get(interaction.guild.text_channels, id=INTRO_CHANNEL_ID)
                await general.send(f"{m.mention}, no enviaste tu Steam Hex en <#{steam_channel.id}>.")

        # Enviar el embed informando que la introducción comenzó
        embed = discord.Embed(
            title="Introducción iniciada",
            description="La introducción está en curso ⏳",
            color=discord.Color.green()
        )
        embed.set_footer(text=f"Iniciada por {interaction.user}", icon_url=interaction.user.display_avatar.url)

        view = discord.ui.View(timeout=None)
        view.add_item(IntroButton(interaction.user.id))
        msg = await interaction.channel.send(embed=embed, view=view)

        # Guardar la sesión de intro activa
        current_intro = {
            "message": msg,
            "start_time": datetime.now(argentina_tz)
        }

        await interaction.followup.send("Introducción iniciada y canal cerrado.", ephemeral=True)

        # Cambiar el estado del bot
        await client.change_presence(
            activity=discord.Activity(type=discord.ActivityType.listening, name=f"Introducción en curso!")
        )

    # ========================================
    # Comando /intro_finish
    # Llama a la función core 
    # ========================================
    @app_commands.command(name="intro_finish", description="Finaliza la introducción")
    @app_commands.checks.has_permissions(kick_members=True)
    async def intro_finish(interaction: Interaction):
        await finish_intro(interaction, interaction.client)

    # ========================================
    # Función core para finalizar la introducción
    # Finaliza la introducción, abre el canal y calcula la duración
    # ========================================
    async def finish_intro(interaction: Interaction, client: discord.Client):
        global current_intro
        await interaction.response.defer(ephemeral=True)

        # Si no hay introducción activa
        if current_intro is None:
            await interaction.followup.send("No hay introducción en curso.", ephemeral=True)
            return

        # Reabro el canal de voz
        voice_channel = discord.utils.get(interaction.guild.voice_channels, id=INTRO_CHANNEL_ID)
        role = discord.utils.get(interaction.guild.roles, id=INTRO_ROLE_ID)

        overwrite = voice_channel.overwrites_for(role)
        overwrite.connect = True
        await voice_channel.set_permissions(role, overwrite=overwrite)

        # Calculo la duración
        end_time = datetime.now(argentina_tz)
        duration = end_time - current_intro["start_time"]
        h, rem = divmod(int(duration.total_seconds()), 3600)
        m, s = divmod(rem, 60)
        formatted = f"{h:02}:{m:02}:{s:02}"

        # Actualizo el mensaje original con la duración
        embed = discord.Embed(title="Introducción finalizada", color=discord.Color.red())
        embed.add_field(name="Duración", value=f"🕑 {formatted}", inline=False)
        embed.set_footer(text=f"Finalizada por {interaction.user}", icon_url=interaction.user.display_avatar.url)
        await current_intro["message"].edit(embed=embed, view=None)

        # Reemplazar attendance: borrar la vieja y registrar quienes están en el canal de voz ahora
        today_intro = db.get_today_intro()
        if today_intro and today_intro.get("id"):
            intro_id = today_intro["id"]
            head_role = discord.utils.get(interaction.guild.roles, id=HEAD_ROLE_ID)
            instructor_role = discord.utils.get(interaction.guild.roles, id=INSTRUCTOR_ROLE_ID)
            attendees = [
                m.id for m in voice_channel.members
                if not m.bot
                and (head_role not in m.roles if head_role else True)
                and (instructor_role not in m.roles if instructor_role else True)
            ]
            db.set_intro_attendees(intro_id, attendees)

        db.mark_today_intro_done()

        # Deshabilitar el mensaje de anuncio
        if today_intro and today_intro.get("message_id"):
            try:
                announces_channel = discord.utils.get(interaction.guild.text_channels, id=int(os.getenv("ANNOUNCES_CHANNEL_ID")))
                if announces_channel:
                    old_msg = await announces_channel.fetch_message(today_intro["message_id"])
                    disabled_view = discord.ui.View()
                    disabled_btn = discord.ui.Button(
                        label="Introducción finalizada",
                        emoji="❌",
                        style=discord.ButtonStyle.secondary,
                        disabled=True
                    )
                    disabled_view.add_item(disabled_btn)
                    await old_msg.edit(view=disabled_view)
            except Exception:
                pass  # si el mensaje ya no existe, no importa

        # Limpio estado
        current_intro = None
        await interaction.followup.send("Introducción finalizada y canal abierto.", ephemeral=True)
        await client.change_presence(status=discord.Status.online, activity=None)


    # Devolver los comandos a registrar
    return [intro_start, intro_finish]