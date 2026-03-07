# === Imports ===
import discord
from discord import app_commands
from discord.ui import Button, View, Modal, TextInput
from datetime import datetime, timedelta, time, date
from typing import Optional
from dotenv import load_dotenv
import os
import pytz

# === Cargar el id de los canales para el feedback al aprobar o desaprobar a un usuario ===
load_dotenv()
PASSED_CHANNEL_ID = int(os.getenv("PASSED_CHANNEL_ID"))
FAILED_CHANNEL_ID = int(os.getenv("FAILED_CHANNEL_ID"))
REGISTER_CHANNEL_ID = int(os.getenv("REGISTER_CHANNEL_ID"))
INTRO_PANEL_CHANNEL_ID = int(os.getenv("INTRO_PANEL_CHANNEL_ID"))

# === Funciones de base de datos ===
from .. import db
from bot.events.intro import intro_event

# === Configuración de zona horaria (Argentina) ===
argentina_tz = pytz.timezone('America/Argentina/Buenos_Aires')

# ================================
# Componente: Botón para editar orales
# Cuando se clickea, abre un modal para editar
# ================================
class EditOralesButton(Button):
    def __init__(self, user: discord.Member, date_str: str, parent_view=None):
        # Le pongo de label el nombre del usuario
        super().__init__(label=user.display_name, style=discord.ButtonStyle.primary)
        self.user = user
        self.date_str = date_str
        self.parent_view = parent_view

    async def callback(self, interaction: discord.Interaction):
        # Abre el modal cuando se toca el botón
        modal = EditOralesModal(self.user, self.date_str, parent_view=self.parent_view)
        await interaction.response.send_modal(modal)

# ================================
# Componente: Modal para editar la cantidad de orales
# ================================
class EditOralesModal(Modal, title="Editar cantidad de orales"):
    def __init__(self, user: discord.Member, date_str: str, parent_view=None):
        super().__init__()
        self.user = user
        self.date_str = date_str
        self.date_display = date.fromisoformat(date_str).strftime("%d/%m")
        self.parent_view = parent_view

        # Campo de texto para ingresar la cantidad nueva
        self.add_item(TextInput(label="Nueva cantidad", placeholder="Ej: 3", min_length=1, max_length=3))

    async def on_submit(self, interaction: discord.Interaction):
        try:
            # Validación de entrada
            daily_count = int(self.children[0].value)
            if daily_count < 0:
                raise ValueError("La cantidad no puede ser negativa.")

            # Guardo en la base de datos
            db.set_daily_count(self.user.id, daily_count, self.date_str)

            # Notificación privada
            await interaction.response.send_message(
                f"✅ Cantidad de orales corregidos por {self.user.mention} el {self.date_str} actualizada a {daily_count}.",
                ephemeral=True
            )

            # Log público en canal de log
            cmd_channel = discord.utils.get(interaction.guild.text_channels, id=REGISTER_CHANNEL_ID)
            if cmd_channel:
                log_embed = discord.Embed(
                    title="📝 Edición manual de orales",
                    color=discord.Color.orange()
                )
                log_embed.add_field(name="Usuario", value=self.user.mention, inline=True)
                log_embed.add_field(name="Fecha", value=self.date_display, inline=True)
                log_embed.add_field(name="Nueva cantidad", value=str(daily_count), inline=True)
                log_embed.set_footer(text=f"Editado por {interaction.user}", icon_url=interaction.user.display_avatar.url)
                await cmd_channel.send(embed=log_embed)

            # Actualizar el mensaje original del embed si existe
            if self.parent_view and self.parent_view.message:
                # Recalcular los datos y actualizar el embed
                miembros_permisos = self.parent_view.miembros_permisos
                data_dia = {}
                for miembro in miembros_permisos:
                    count = db.get_daily_count(miembro.id, date.fromisoformat(self.date_str))
                    if count > 0:
                        data_dia[str(miembro.id)] = count
                embed = build_orales_embed(self.date_str, data_dia, interaction, edit_mode=True)
                new_view = OralesView(datetime.strptime(self.date_str, "%Y-%m-%d").date(), interaction, miembros_permisos, data_dia, edit_mode=True, message=self.parent_view.message)
                await self.parent_view.message.edit(embed=embed, view=new_view)

        except ValueError:
            await interaction.response.send_message("`❌` Ingresa un número válido para la cantidad.", ephemeral=True)
        except Exception as e:
            await interaction.response.send_message(f"`❌` Error al guardar los cambios: {e}", ephemeral=True)

# ================================
# Componente: View para claimear las intros mediante botones
# ================================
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

# ================================
# View para orales
# Lista cuántos orales corrigió cada ayudante en una fecha
# Permite editar desde botones -> modal
# ================================
class OralesView(View):
    def __init__(self, fecha: datetime.date, interaction: discord.Interaction, miembros_permisos, data_dia, edit_mode=False, message=None):
        super().__init__(timeout=180)
        self.fecha = fecha
        self.interaction = interaction
        self.miembros_permisos = miembros_permisos
        self.data_dia = data_dia
        self.edit_mode = edit_mode
        self.message = message  # Guarda el mensaje para poder editarlo luego
        self.update_buttons()

    def update_buttons(self):
        self.clear_items()
        today = datetime.now(argentina_tz).date()
        if not self.edit_mode:
            # Botón para ir a la fecha anterior
            self.add_item(FechaNavButton(label="⬅️", delta=-1))
            # Botón para ir a la fecha siguiente solo si no es hoy
            if self.fecha < today:
                self.add_item(FechaNavButton(label="➡️", delta=1))
            # Botón de lápiz para entrar en modo edición
            self.add_item(EnterEditModeButton())
        else:
            # En modo edición: un botón por usuario para editar
            for uid in self.data_dia:
                user = self.interaction.guild.get_member(int(uid))
                if user:
                    self.add_item(EditOralesButton(user=user, date_str=str(self.fecha), parent_view=self))
            # Botón para salir del modo edición
            self.add_item(ExitEditModeButton())

class FechaNavButton(Button):
    def __init__(self, label, delta):
        super().__init__(label=label, style=discord.ButtonStyle.secondary)
        self.delta = delta

    async def callback(self, interaction: discord.Interaction):
        view: OralesView = self.view
        nueva_fecha = view.fecha + timedelta(days=self.delta)
        fecha_str = str(nueva_fecha)
        miembros_permisos = [
            m for m in interaction.guild.members
            if m.guild_permissions.kick_members and not m.bot
        ]
        data_dia = {}
        for miembro in miembros_permisos:
            count = db.get_daily_count(miembro.id, date.fromisoformat(fecha_str))
            if count > 0:
                data_dia[str(miembro.id)] = count
        embed = build_orales_embed(nueva_fecha, data_dia, interaction, edit_mode=False)
        new_view = OralesView(nueva_fecha, interaction, miembros_permisos, data_dia, edit_mode=False)
        await interaction.response.edit_message(embed=embed, view=new_view)

class EnterEditModeButton(Button):
    def __init__(self):
        super().__init__(emoji="✏️", style=discord.ButtonStyle.primary)

    async def callback(self, interaction: discord.Interaction):
        view: OralesView = self.view
        embed = build_orales_embed(view.fecha, view.data_dia, interaction, edit_mode=True)
        new_view = OralesView(view.fecha, interaction, view.miembros_permisos, view.data_dia, edit_mode=True)
        await interaction.response.edit_message(embed=embed, view=new_view)

class ExitEditModeButton(Button):
    def __init__(self):
        super().__init__(label="Salir", style=discord.ButtonStyle.secondary)

    async def callback(self, interaction: discord.Interaction):
        view: OralesView = self.view
        embed = build_orales_embed(view.fecha, view.data_dia, interaction, edit_mode=False)
        new_view = OralesView(view.fecha, interaction, view.miembros_permisos, view.data_dia, edit_mode=False)
        await interaction.response.edit_message(embed=embed, view=new_view)

def build_orales_embed(fecha, data_dia, interaction, edit_mode=False):
    fecha_str = fecha.strftime("%d/%m")
    if not data_dia:
        desc = "Ningún ayudante corrigió orales en esta fecha."
    elif edit_mode:
        desc = "Selecciona un usuario para editar la cantidad de orales."
    else:
        desc = "Haz clic en el botón ✏️ para editar la cantidad de orales."
    embed = discord.Embed(
        title=f"📚 Orales corregidos - {fecha_str}",
        description=desc,
        color=discord.Color.blurple()
    )
    if data_dia:
        for uid, total in data_dia.items():
            user = interaction.guild.get_member(int(uid))
            if user:
                embed.add_field(
                    name="",
                    value=f"<@{uid}> — **{total}** orales",
                    inline=False
                )
    return embed

#
# /orales
# 

def get_orales_commands(client) -> app_commands.Command:
    @app_commands.command(name="orales", description="Ver y editar los orales corregidos por fecha")
    @app_commands.checks.has_permissions(kick_members=True)
    @app_commands.describe(fecha="Fecha en formato YYYY-MM-DD (opcional, por defecto hoy)")
    async def orales(interaction: discord.Interaction, fecha: Optional[str] = None):
        await interaction.response.defer(ephemeral=True)
        try:
            if fecha:
                fecha_consulta = datetime.strptime(fecha, "%Y-%m-%d").date()
            else:
                fecha_consulta = datetime.now(argentina_tz).date()
        except ValueError:
            await interaction.followup.send("Formato de fecha inválido. Usa YYYY-MM-DD.", ephemeral=True)
            return

        today = datetime.now(argentina_tz).date()
        if fecha_consulta > today:
            await interaction.followup.send("`❌` No puedes consultar orales de una fecha futura.", ephemeral=True)
            return

        miembros_permisos = [
            m for m in interaction.guild.members
            if m.guild_permissions.kick_members and not m.bot
        ]
        data_dia = {}
        for miembro in miembros_permisos:
            count = db.get_daily_count(miembro.id, fecha_consulta)
            if count > 0:
                data_dia[str(miembro.id)] = count

        embed = build_orales_embed(fecha_consulta, data_dia, interaction, edit_mode=False)
        # Enviar mensaje y guardar referencia para edición posterior
        # Cambia view=None por view=discord.ui.View() para evitar el error
        msg = await interaction.followup.send(embed=embed, view=discord.ui.View(), ephemeral=True)
        view = OralesView(fecha_consulta, interaction, miembros_permisos, data_dia, edit_mode=False, message=msg)
        await msg.edit(view=view)

# ================================
# Slash command: /aprobar_oral
# Registra que un usuario pasó el examen oral
# ================================

    @app_commands.command(
        name="aprobar_oral",
        description="Registra que un usuario pasó el examen oral"
    )
    @app_commands.checks.has_permissions(kick_members=True)
    @app_commands.describe(user_id="Discord ID del usuario aprobado")
    async def aprobar_oral_cmd(interaction: discord.Interaction, user_id: str):
        await interaction.response.defer(ephemeral=True)
        try:
            uid = int(user_id)
        except ValueError:
            await interaction.followup.send("`❌` El ID debe ser un número válido.", ephemeral=True)
            return

        instructor_id = interaction.user.id
        now: datetime = datetime.now(argentina_tz)
        log_channel = discord.utils.get(interaction.guild.text_channels, id=REGISTER_CHANNEL_ID)
        passed_channel = discord.utils.get(interaction.guild.text_channels, id=PASSED_CHANNEL_ID)

        try:
            db.oral_pass(uid, instructor_id)
            # Contar y actualizar la cantidad de orales corregidos por el instructor ese día
            daily_count = db.get_daily_count(instructor_id, datetime.now(argentina_tz).date())

            # Enviar el corregido al canal de logs
            if log_channel:
                embed = discord.Embed(
                    title="Examen oral",
                    description=f"**{interaction.user.mention}** tomó el examen oral a <@{user_id}>",
                    color=discord.Color.green()
                )

                # Opcional: agregar campos
                embed.add_field(name="", value=f"Ya lleva **{daily_count} orales** corregidos hoy", inline=False)
                embed.add_field(name="", value=f"✅ Usuario aprobado", inline=False)
                embed.add_field(name="Discord ID", value=f"{user_id}", inline=False)
                await log_channel.send(embed=embed)

            if passed_channel:
                await passed_channel.send(
                    f"`✅` <@{uid}>\n`Instructor:` <@{instructor_id}>\n`Fecha:` {now.date().strftime('%d/%m/%Y')}."
                )

            await interaction.followup.send(
                f"`✅` <@{uid}> aprobado correctamente",
                ephemeral=True
            )
        except Exception as e:
            # Manejo de error por clave primaria duplicada (usuario ya aprobado)
            if "Duplicate entry" in str(e) or "PRIMARY" in str(e) or "UNIQUE" in str(e):
                await interaction.followup.send(
                    f"`❌` El usuario <@{uid}> ya rindió esta semana.",
                    ephemeral=True
                )
            elif "No se puede aprobar:" in str(e):
                await interaction.folowup.send(f"`❌` El usuario <@{uid}> ya está registrado como aprobado.", ephemeral=True)
            else:
                await interaction.followup.send(
                    f"`❌` Error al registrar el aprobado: {e}",
                    ephemeral=True  
                )


# ================================
# Slash command: /desaprobar_oral
# Registra que un usuario desaprobó el examen oral
# ================================
    @app_commands.command(
        name="desaprobar_oral",
        description="Registra que un usuario desaprobó el examen oral"
    )
    @app_commands.checks.has_permissions(kick_members=True)
    @app_commands.describe(user_id="Discord ID del usuario desaprobado", note="Motivo o nota (obligatorio)")
    async def desaprobar_oral_cmd(interaction: discord.Interaction, user_id: str, note: str):
        await interaction.response.defer(ephemeral=True)

        # Validar formato de ID
        try:
            uid = int(user_id)
        except ValueError:
            await interaction.followup.send("`❌` El ID debe ser un número válido.", ephemeral=True)
            return

        instructor_id = interaction.user.id
        now = datetime.now(argentina_tz)
        log_channel = discord.utils.get(interaction.guild.text_channels, id=REGISTER_CHANNEL_ID)
        failed_channel = discord.utils.get(interaction.guild.text_channels, id=FAILED_CHANNEL_ID)

        try:
            db.oral_fail(uid, instructor_id, now, note)

            # Obtener la cantidad actualizada
            daily_count = db.get_daily_count(instructor_id, datetime.now(argentina_tz).date())

            # Enviar el corregido al canal de logs
            if log_channel:
                embed = discord.Embed(
                    title="Examen oral",
                    description=f"{interaction.user} tomó el examen oral a <@{user_id}>",
                    color=discord.Color.green()
                )

                # Opcional: agregar campos
                embed.add_field(name="", value=f"Ya lleva {daily_count} orales corregidos hoy", inline=False)
                embed.add_field(name="", value=f"❌ Usuario desaprobado", inline=False)
                embed.add_field(name="Nota", value=f"{note}", inline=False)
                embed.add_field(name="Discord ID", value=f"<@{user_id}>", inline=False)
                await log_channel.send(embed=embed)                

            # Notificar en canal de desaprobados
            if failed_channel:
                await failed_channel.send(
                    f"`❌` <@{uid}> | {uid} \n`Instructor:` <@{instructor_id}>\n`Fecha:` {now.date().isoformat()}.\n`Motivo:` {note}"
                )

            # Confirmar al ejecutor
            await interaction.followup.send(
                f"`❌` Usuario <@{uid}> desaprobado correctamente.",
                ephemeral=True
            )

        except Exception as e:
            if "No se puede aprobar:" in str(e) or "Duplicate Entry" in str(e) or "PRIMARY" in str(e) or "UNIQUE" in str(e):
                await interaction.followup.send(f"`❌` El usuario <@{uid}> ya rindió esta semana.", ephemeral=True)
            else:
                await interaction.followup.send(
                    f"`❌` Error al registrar el desaprobado: {e}",
                    ephemeral=True
                )

# ================================
# Slash command: /opos
# Inicia las oposiciones de manera limpia
# ================================
    @app_commands.command(
        name="opos",
        description="Inicia las oposiciones de manera limpia"
    )
    @app_commands.checks.has_permissions(ban_members=True)              # SOLO SE PUEDE USAR SI EL USUARIO TIENE PERMISOS PARA BANEAR USUARIOS
                                        # LA IDEA ES QUE SOLO LAS PERSONAS CON MAYOR RANGO LO PUEDAN HACER, HAY QUE AJUSTARLO A LOS PERMISOS DE CADA GUILD
    async def opos(interaction: discord.Interaction, inicio: str, final: str):
        await interaction.response.defer()

        channel = interaction.guild.get_channel(INTRO_PANEL_CHANNEL_ID)
        start_date = datetime.strptime(inicio, "%Y-%m-%d").date()
        end_date = datetime.strptime(final, "%Y-%m-%d").date()

        if end_date < start_date:
            await interaction.followup.send("`❌` La fecha de final no puede ser anterior a la de inicio")
            return

        overlaps = db.overlaps_week(start_date, end_date)

        if channel and not overlaps:
            embed = build_intros_embed(start_date, end_date)
            try:
                msg = await channel.send(embed=embed)
                db.create_new_week(start_date, end_date, msg.id)
                view = IntroClaimView(start_date, end_date, client)
                await msg.edit(view=view)
                await interaction.followup.send("`✅` Se iniciaron las opos correctamente", ephemeral=True)
                return
            except ValueError as e:
                await interaction.followup.send(f"`❌` No pudieron iniciarse las opos: {e}", ephemeral=True)
                return
        elif overlaps:
            await interaction.followup.send(f"`❌` No pudieron iniciarse las opos: la semana indicada se superpone con una semana existente")
        elif not channel:
            await interaction.followup.send(f"`❌` No pudieron inciarse las opos: no se pudo obtener el canal del panel de intros")
            

# ================================
# Slash command: /minimum
# Consulta si se cumplió el mínimo diario
# ================================
    @app_commands.command(
        name="minimum",
        description="Consulta si cumpliste tu mínimo diario"
    )
    @app_commands.checks.has_permissions(ban_members=True)              
    async def minimum(interaction: discord.Interaction):
        if db.isinstructor(interaction.user) == False:
            await interaction.followup.send(f"`❌` No estás registrado como un instructor")
            return
        await interaction.response.defer()
        today = str(datetime.now(argentina_tz).date())
        count = db.get_count(interaction.user.id, today)
        minimum = db.get_minimum(interaction.user.id)
        if count >= minimum:
            await interaction.followup.send(f"`✅` Ya cumpliste tu mínimo diario: vas {count} orales corregidos")
        else:
            diff = count - minimum
            await interaction.followup.send(f"`❌` Todavía no cumpliste tu mínimo diario: te faltan {diff} orales")

# ================================
# Slash command: /userweek
# Consulta el estado de la semana de un usuario
# ================================
    @app_commands.command(
        name="userweek",
        description="Consulta el estado de la semana de un usuario"
    )
    @app_commands.checks.has_permissions(ban_members=True)
    async def userweek(interaction: discord.Interaction, user: discord.Member):
        await interaction.response.defer()

        if not db.isinstructor(user.id):
            await interaction.followup.send(f"{user.mention} no es un instructor!", ephemeral=True)
            return
        
        week = db.get_current_week()

        weekstart = week["date_start"]
        weekend = week["date_end"]

        start_date = datetime.strptime(weekstart, "%Y-%m-%d").date()
        end_date = datetime.strptime(weekend, "%Y-%m-%d").date()

        current_date = start_date

        embed = discord.Embed(
            title=f"Semana de {user}",
            description="",
            color=discord.Color.green()
        )

        today = datetime.now(argentina_tz).date()


        while current_date <= end_date and current_date <= today:
            fecha_str = current_date.strftime("%Y-%m-%d")
            
            count = db.get_daily_count(user.id, date.fromisoformat(fecha_str))

            embed.add_field(
                name=fecha_str,
                value=f"Orales: {count}",
                inline=True
            )

            current_date += timedelta(days=1)
            
        await interaction.followup.send(embed=embed, ephemeral=True)

    # Devolver todos los comandos bajo get_orales_commands
    return [orales, aprobar_oral_cmd, desaprobar_oral_cmd, opos, minimum, userweek]

def is_valid_time(s):
    try:
        time.fromisoformat(s)
        return True
    except ValueError:
        return False

## TODO sacar boton finalizar intro cuando se termina la intro 
