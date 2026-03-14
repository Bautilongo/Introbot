from discord.ext import tasks
import discord
from discord.ui import Button, View, Modal, TextInput
from datetime import datetime, timedelta, time, date
import asyncio
import pytz
from dotenv import load_dotenv
from zoneinfo import ZoneInfo
import os

from .. import db
from bot.events.intro import intro_event

load_dotenv()
INTRO_PANEL_CHANNEL_ID = int(os.getenv("INTRO_PANEL_CHANNEL_ID"))
GUILD_ID = int(os.getenv("GUILD_ID"))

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
                button.callback = self.make_unactive_callback(current_date, current_day["instructor_id"], current_day["id"])
                button.style=discord.ButtonStyle.secondary
            else:
                button.callback = self.make_active_callback(current_date)
            self.add_item(button)
            current_date += timedelta(days=1)

    def make_active_callback(self, date_value):
        async def callback(interaction: discord.Interaction):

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
                    if not is_valid_time(hour):
                        await modal_interaction.followup.send('`❌` Debes ingresar un horario válido en el formato HH:MM', ephemeral=True)
                        return

                    instructor_id = interaction.user.id
                    claim_id = db.day_claim(instructor_id, hour, date_value)
                    if not claim_id:
                        await modal_interaction.followup.send(
                            f"`❌` Lo siento, alguien más ya reclamó {date_value}", ephemeral=True
                        )
                        return

                    for item in self.children:
                        if isinstance(item, discord.ui.Button) and item.custom_id == f"claim_{date_value.isoformat()}":
                            item.style = discord.ButtonStyle.secondary
                            item.callback = self.make_unactive_callback(date_value, instructor_id, claim_id)
                            await intro_event(self.Client)
                    

                    await modal_interaction.message.edit(embed=build_intros_embed(self.start, self.end), view=self)
                    await modal_interaction.followup.send(
                        f"`✅` Reclamaste el día {date_value} a las {hour}",
                        ephemeral=True
                    )
            await interaction.response.send_modal(ClaimModal())

        return callback
    
    def make_unactive_callback(self, date_value, instructor_id, claim_id):
        async def callback(interaction: discord.Interaction):
            if interaction.user.id != instructor_id:
                await interaction.response.send_message(f"`❌` Este día ya fue reclamado por <@{instructor_id}>",ephemeral=True) 
            else:
                db.day_unclaim(claim_id)
                for item in self.children:
                    if isinstance(item, discord.ui.Button) and item.custom_id == f"claim_{date_value.isoformat()}":
                        item.style = discord.ButtonStyle.success
                        item.callback = self.make_active_callback(date_value)
                        await intro_event(self.Client)
                await interaction.response.edit_message(embed=build_intros_embed(self.start, self.end), view=self)
                await interaction.followup.send(f'`✅` Cancelaste tu claim para el {date_value.strftime("%d/%m/%Y")}', ephemeral=True)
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
    for day in occupied_days:
        print(day["date"], day["instructor_id"], day["id"], day["hour"])

    current_date = start_date
    while current_date <= end_date:
        date_str = current_date.isoformat()  # "YYYY-MM-DD"

        if date_str in occupied_days_dict:
            current_day = occupied_days_dict[date_str]
            value = f"Reclamado por <@{current_day['instructor_id']}> para las {current_day['hour']}hs"
        else:
            value = "(Disponible)"

        dias = ["Lun", "Mar", "Mie", "Jue", "Vie", "Sab", "Dom"]

        embed.add_field(
            name=f'{dias[current_date.weekday()]} {current_date.strftime("%d/%m")}',
            value=value,
            inline=False
        )

        current_date += timedelta(days=1)

    return embed

#
# Funciones auxiliares
#

def is_valid_time(s):
    try:
        time.fromisoformat(s)
        return True
    except ValueError:
        return False
