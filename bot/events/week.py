from bot.commands.intro import argentina_tz
from discord.ext import tasks
import discord
from discord.ui import Button, View, Modal, TextInput
from datetime import datetime, timedelta, time, date
from dotenv import load_dotenv
import os
from typing import Literal

from .. import db
from bot.events.intro import intro_event
from bot.events.minimum import minimum


load_dotenv()
INTRO_PANEL_CHANNEL_ID = int(os.getenv("INTRO_PANEL_CHANNEL_ID"))
GUILD_ID = int(os.getenv("GUILD_ID"))
LOGS_CHANNEL_ID = int(os.getenv("LOGS_CHANNEL_ID"))

#
# Función para iniciar las opos
#

async def opos(start_date: date, end_date: date, client: discord.Client, kind: int):
    GUILD = client.get_guild(GUILD_ID)

    channel = GUILD.get_channel(INTRO_PANEL_CHANNEL_ID)

    overlaps = db.overlaps_week(start_date, end_date)

    if channel and not overlaps:
        embed = build_intros_embed(start_date, end_date)
        try:
            msg = await channel.send(embed=embed)
            db.create_new_week(start_date, end_date, msg.id, kind)
            view = IntroClaimView(start_date, end_date, client)
            await msg.edit(view=view)
            return
        except ValueError as e:
            return
    elif overlaps:
        return
    elif not channel:
        return


#
# View para el panel de intros
#

class IntroClaimView(discord.ui.View):
    def __init__(self, start_date, end_date, Client):
        super().__init__(timeout=None)
        db_occupied_days = db.get_occupied_days() 
        self.occupied_days = db_occupied_days if db_occupied_days is not None else []
        self.start = start_date
        self.end = end_date
        self.Client = Client
        occupied_days_dates = []
        for day in self.occupied_days:
            occupied_days_dates.append(day["date"])
        current_date = start_date

        while current_date <= end_date:
            button = discord.ui.Button(
                label=current_date.strftime("%d/%m/%Y"),
                style=discord.ButtonStyle.success,
                custom_id=f"claim_{current_date.isoformat()}"
                )

            if current_date.isoformat() in occupied_days_dates:
                current_day = next(
                    (day for day in self.occupied_days if day["date"] == current_date.isoformat()),
                    None
                )
                button.callback = self.make_unactive_callback(current_date, current_day["instructor_id"], current_day["helper_id"], current_day["id"])
                if current_day["helper_id"]:
                    button.style=discord.ButtonStyle.secondary
                else:
                    button.style=discord.ButtonStyle.primary
            else:
                button.callback = self.make_active_callback(current_date)
            self.add_item(button)
            current_date += timedelta(days=1)

    def make_active_callback(self, date_value):
        async def callback(interaction: discord.Interaction):

            # Prevent claiming a past day
            if date_value < datetime.now(argentina_tz).date():
                await interaction.response.send_message("`❌` No puedes reclamar un día que ya pasó.", ephemeral=True)
                return

            class ClaimModal(Modal, title=f"Reclamar día {date_value}"):
                hora_input = discord.ui.TextInput(
                    custom_id="hora input",
                    style=discord.TextStyle.short,
                    label="Hora (formato HH:MM)",
                    placeholder="ej: 20:00, formato reloj de 24hs",
                    min_length=4,
                    max_length=5,
                    required=True
                )
                
                async def on_submit(modal_self, modal_interaction: discord.Interaction):
                    await modal_interaction.response.defer()
                    hour = modal_self.hora_input.value.strip()
                    time_ = valid_time(hour)
                    if not time_:
                        await modal_interaction.followup.send("`❌` Debes ingresar un horario válido en el formato HH:MM", ephemeral=True)
                        return

                    # Si el día a reclamar es hoy, la hora no puede ser anterior a la actual
                    if date_value == datetime.now(argentina_tz).date():
                        if time_ <= datetime.now(argentina_tz).time():
                            await modal_interaction.followup.send("`❌` No podés reclamar una hora que ya pasó.", ephemeral=True)
                            return

                    instructor_id = interaction.user.id
                    try:
                        claim_id = db.day_claim(instructor_id, time_.strftime("%H:%M"), date_value)
                    except Exception as e:
                        await modal_interaction.followup.send(str(e), ephemeral=True)
                        return
                    
                    if not claim_id:
                        await modal_interaction.followup.send(
                            f"`❌` Lo siento, alguien más ya reclamó {date_value.strftime("%d/%m/%Y")}", ephemeral=True
                        )
                        return

                    for item in self.children:
                        if isinstance(item, discord.ui.Button) and item.custom_id == f"claim_{date_value.isoformat()}":
                            item.style = discord.ButtonStyle.primary
                            item.callback = self.make_unactive_callback(date_value, instructor_id, None, claim_id)
                            await intro_event(self.Client)
                    

                    await modal_interaction.message.edit(embed=build_intros_embed(self.start, self.end), view=self)
                    await modal_interaction.followup.send(
                        f"`✅` Reclamaste el día {date_value.strftime('%d/%m/%Y')} a las {time_.strftime("%H:%M")}",
                        ephemeral=True
                    )
            await interaction.response.send_modal(ClaimModal())

        return callback
    
    def make_unactive_callback(self, date_value, instructor_id, helper_id, claim_id):
        async def callback(interaction: discord.Interaction):
            if interaction.user.id == instructor_id:
                # No se puede cancelar si la intro ya finalizó
                intro_row = next((d for d in (db.get_occupied_days() or []) if d["id"] == claim_id), None)
                if intro_row and intro_row["done"] == 1:
                    await interaction.response.send_message("`❌` No podés cancelar una introducción que ya finalizó.", ephemeral=True)
                    return

                announce_message_id = db.day_unclaim(interaction.user.id, claim_id)
                if announce_message_id is None and db.get_occupied_days() is not None:
                    # rowcount fue 0, significa que el claim ya fue alterado
                    row_check = next(
                        (d for d in (db.get_occupied_days() or []) if d["id"] == claim_id),
                        None
                    )
                    if row_check and row_check["instructor_id"] is not None:
                        await interaction.response.send_message(f"`❌` Hubo un problema cancelando este reclamo. Quizá ya fue alterado.", ephemeral=True)
                        return

                # Deshabilitar el mensaje de anuncio viejo si existía
                if announce_message_id:
                    try:
                        announces_channel = discord.utils.get(interaction.guild.text_channels, id=int(os.getenv("ANNOUNCES_CHANNEL_ID")))
                        if announces_channel:
                            old_msg = await announces_channel.fetch_message(announce_message_id)
                            disabled_view = discord.ui.View()
                            disabled_btn = discord.ui.Button(
                                label="Introducción cancelada",
                                emoji="❌",
                                style=discord.ButtonStyle.secondary,
                                disabled=True
                            )
                            disabled_view.add_item(disabled_btn)
                            await old_msg.edit(view=disabled_view)
                    except Exception:
                        pass  # si el mensaje ya no existe, no importa

                for item in self.children:
                    if isinstance(item, discord.ui.Button) and item.custom_id == f"claim_{date_value.isoformat()}":
                        item.style = discord.ButtonStyle.success
                        item.callback = self.make_active_callback(date_value)
                        await intro_event(self.Client)
                await interaction.response.edit_message(embed=build_intros_embed(self.start, self.end), view=self)
                await interaction.followup.send(f"`✅` Cancelaste tu claim para el {date_value.strftime('%d/%m/%Y')}", ephemeral=True)
            elif interaction.user.id == helper_id:
                success = db.day_unclaim_helper(interaction.user.id, claim_id)
                if not success:
                    await interaction.response.send_message(f"`❌` Hubo un problema cancelando tu reclamo como ayudante. Quizá ya fue alterado.", ephemeral=True)
                    return
                for item in self.children:
                    if isinstance(item, discord.ui.Button) and item.custom_id == f"claim_{date_value.isoformat()}":
                        item.style = discord.ButtonStyle.primary
                        item.callback = self.make_unactive_callback(date_value, instructor_id, None, claim_id)
                await interaction.response.edit_message(embed=build_intros_embed(self.start, self.end), view=self)
                await interaction.followup.send(f"`✅` Cancelaste tu claim como ayudante para el {date_value.strftime('%d/%m/%Y')}", ephemeral=True)
            elif helper_id is None:
                success = db.day_claim_helper(interaction.user.id, claim_id)
                if not success:
                    await interaction.response.send_message(f"`❌` Ese puesto de ayudante acaba de ser ocupado. Refresca la vista.", ephemeral=True)
                    return
                for item in self.children:
                    if isinstance(item, discord.ui.Button) and item.custom_id == f"claim_{date_value.isoformat()}":
                        item.style = discord.ButtonStyle.secondary
                        item.callback = self.make_unactive_callback(date_value, instructor_id, interaction.user.id, claim_id)
                await interaction.response.edit_message(embed=build_intros_embed(self.start, self.end), view=self)
                await interaction.followup.send(f"`✅` Reclamaste como ayudante para el {date_value.strftime('%d/%m/%Y')}", ephemeral=True)
            else:
                await interaction.response.send_message(f"`❌` Este día ya está lleno (Encargado: <@{instructor_id}>, Ayudante: <@{helper_id}>)", ephemeral=True) 

                await interaction.followup.send(f"`✅` Cancelaste tu claim para el {date_value.strftime('%d/%m/%Y')}", ephemeral=True)
        return callback

def build_intros_embed(start_date, end_date):
    embed = discord.Embed(
        title="`📢` Reclamo de días de introducción de oposiciones",
        description="**Ayudantes**: elijan un día y hora para dar la introducción durante las oposiciones.\nHaz clic en el botón del día para reclamarlo. Si ya reclamaste, puedes cancelar.",
        color=discord.Color.blue()
    )

    occupied_days = db.get_occupied_days()
    if occupied_days is None:
        occupied_days = []
    occupied_days_dict = {day["date"]: day for day in occupied_days}  # para acceso rápido por fecha

    current_date = start_date
    while current_date <= end_date:
        date_str = current_date.isoformat()  # "YYYY-MM-DD"

        if date_str in occupied_days_dict:
            current_day = occupied_days_dict[date_str]
            value = f"Reclamado por <@{current_day['instructor_id']}> para las {current_day['hour']}hs"
            if current_day["helper_id"]:
                value += f"\nAyudante: <@{current_day['helper_id']}>"
            else:
                value += "\nAyudante: *(Disponible)*"
        else:
            value = "(Disponible para Encargado)"

        dias = ["Lun", "Mar", "Mie", "Jue", "Vie", "Sab", "Dom"]

        embed.add_field(
            name=f"{dias[current_date.weekday()]} {current_date.strftime('%d/%m')}",
            value=value,
            inline=False
        )

        current_date += timedelta(days=1)

    return embed

def setup_close_event(client):
    @tasks.loop(minutes=30)
    async def close_event():
        print("en el close event")
        week = db.get_week_by_date(datetime.now(argentina_tz).date())
        if week:
            print("Hay una week")
            return
        
        last_week = db.get_last_week()
        if last_week:
            print("Hay semana para finalizar")
            channel = client.get_channel(LOGS_CHANNEL_ID)
            if not channel:
                channel = await client.fetch_channel(LOGS_CHANNEL_ID)
            await minimum(client, last_week)

            print("finalizando...")
            db.end_week(last_week["id"])

    close_event.start()

#
# Funciones auxiliares
#

def valid_time(s) -> Literal[False]|time:
    try:
        return datetime.strptime(s.replace(".", ":"), "%H:%M").time()
    except ValueError:
        return False