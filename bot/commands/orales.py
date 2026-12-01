# === Imports ===
import discord
from discord import app_commands
from discord.ui import Button, View, Modal, TextInput
from datetime import datetime, timedelta, time, date
from typing import Optional
from dotenv import load_dotenv
import os
from zoneinfo import ZoneInfo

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
argentina_tz = ZoneInfo('America/Argentina/Buenos_Aires')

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
            previous_amount = db.get_daily_count(self.user.id, date.fromisoformat(self.date_str))  # Asegurar que exista el registro
            db.set_daily_count(self.user.id, daily_count, date.fromisoformat(self.date_str))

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
                log_embed.add_field(name="Cantidad anterior", value=str(previous_amount), inline=False)
                log_embed.add_field(name="Nueva cantidad", value=str(daily_count), inline=False)
                log_embed.set_footer(text=f"Editado por {interaction.user}", icon_url=interaction.user.display_avatar.url)
                await cmd_channel.send(embed=log_embed)

            # Actualizar el mensaje original del embed si existe
            if self.parent_view and self.parent_view.message:
                # Recalcular los datos y actualizar el embed
                instructors = self.parent_view.instructors
                data_dia = {}
                for instructor in instructors:
                    count = db.get_daily_count(instructor['id'], date.fromisoformat(self.date_str))
                    if count > 0:
                        data_dia[str(instructor['id'])] = count
                embed = build_orales_embed(self.date_str, data_dia, interaction, edit_mode=True)
                new_view = OralesView(datetime.strptime(self.date_str, "%Y-%m-%d").date(), interaction, instructors, data_dia, edit_perms=True, edit_mode=True, message=self.parent_view.message)
                await self.parent_view.message.edit(embed=embed, view=new_view)

        except ValueError:
            await interaction.response.send_message("`❌` Ingresa un número válido para la cantidad.", ephemeral=True)
        except Exception as e:
            await interaction.response.send_message(f"`❌` Error al guardar los cambios: {e}", ephemeral=True)


# ================================
# View para orales
# Lista cuántos orales corrigió cada ayudante en una fecha
# Permite editar desde botones -> modal
# ================================
class OralesView(View):
    def __init__(self, date_: date, interaction: discord.Interaction, instructors, data_dia, edit_perms, edit_mode=False, message=None):
        super().__init__(timeout=180)
        self.date = date_
        self.interaction = interaction
        self.instructors = instructors
        self.data_dia = data_dia
        self.edit_perms = edit_perms
        self.edit_mode = edit_mode
        self.message = message  # Guarda el mensaje para poder editarlo luego
        self.update_buttons()

    def update_buttons(self):
        self.clear_items()
        today = datetime.now(argentina_tz).date()
        if not self.edit_perms:
            # Si no tiene permisos de edición, solo mostrar los botones de navegación
            self.add_item(DateNavButton(label="⬅️", delta=-1, instructors=self.instructors))
            if self.date < today:
                self.add_item(DateNavButton(label="➡️", delta=1, instructors=self.instructors))
            return
        if not self.edit_mode:
            # Botón para ir a la fecha anterior
            self.add_item(DateNavButton(label="⬅️", delta=-1, instructors=self.instructors))
            # Botón para ir a la fecha siguiente solo si no es hoy
            if self.date < today:
                self.add_item(DateNavButton(label="➡️", delta=1, instructors=self.instructors))
            # Botón de lápiz para entrar en modo edición
            self.add_item(EnterEditModeButton())
        else:
            # En modo edición: un botón por usuario para editar
            for uid in self.data_dia:
                user = self.interaction.guild.get_member(int(uid))
                if user:
                    self.add_item(EditOralesButton(user=user, date_str=str(self.date), parent_view=self))
            # Botón para salir del modo edición
            self.add_item(ExitEditModeButton())

class DateNavButton(Button):
    def __init__(self, label, delta, instructors):
        super().__init__(label=label, style=discord.ButtonStyle.secondary)
        self.delta = delta
        self.instructors = instructors

    async def callback(self, interaction: discord.Interaction):
        view: OralesView = self.view
        new_date = view.date + timedelta(days=self.delta)
        fecha_str = str(new_date)
        data_dia = {}
        for instructor in self.instructors:
            count = db.get_daily_count(instructor['id'], date.fromisoformat(fecha_str))
            if count > 0:
                data_dia[str(instructor['id'])] = count
        embed = build_orales_embed(new_date, data_dia, interaction, edit_mode=False)
        new_view = OralesView(new_date, interaction, self.instructors, data_dia, edit_perms=view.edit_perms, edit_mode=False)
        await interaction.response.edit_message(embed=embed, view=new_view)

class EnterEditModeButton(Button):
    def __init__(self):
        super().__init__(emoji="✏️", style=discord.ButtonStyle.primary)

    async def callback(self, interaction: discord.Interaction):
        view: OralesView = self.view
        embed = build_orales_embed(view.date, view.data_dia, interaction, edit_mode=True)
        new_view = OralesView(view.date, interaction, view.instructors, view.data_dia, edit_perms=view.edit_perms, edit_mode=True)
        await interaction.response.edit_message(embed=embed, view=new_view)

class ExitEditModeButton(Button):
    def __init__(self):
        super().__init__(label="Salir", style=discord.ButtonStyle.secondary)

    async def callback(self, interaction: discord.Interaction):
        view: OralesView = self.view
        embed = build_orales_embed(view.date, view.data_dia, interaction, edit_mode=False)
        new_view = OralesView(view.date, interaction, view.instructors, view.data_dia, edit_perms=view.edit_perms, edit_mode=False)
        await interaction.response.edit_message(embed=embed, view=new_view)

def build_orales_embed(date_: date, data_dia, interaction: discord.Interaction, edit_mode=False):
    date_str = date_.strftime("%d/%m")
    if not data_dia:
        desc = "Ningún ayudante corrigió orales en esta fecha."
    elif edit_mode:
        desc = "Selecciona un usuario para editar la cantidad de orales."
    else:
        desc = "Haz clic en el botón ✏️ para editar la cantidad de orales."
    embed = discord.Embed(
        title=f"📚 Orales corregidos - {date_str}",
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

def get_orales_commands() -> app_commands.Command:
    @app_commands.command(name="orales", description="Ver y editar los orales corregidos por fecha")
    @app_commands.checks.has_permissions(kick_members=True)
    @app_commands.describe(date_="Fecha en formato YYYY-MM-DD (opcional, por defecto hoy)")
    async def orales(interaction: discord.Interaction, date_: Optional[str] = None):
        await interaction.response.defer(ephemeral=True)
        if not db.isinstructor(interaction.user.id):
            await interaction.followup.send("`❌` No estás registrado como un instructor.", ephemeral=True)
            return

        edit_perms = interaction.user.guild_permissions.ban_members

        try:
            if date_:
                query_date = datetime.strptime(date_, "%Y-%m-%d").date()
            else:
                query_date = datetime.now(argentina_tz).date()
        except ValueError:
            await interaction.followup.send("Formato de fecha inválido. Usa YYYY-MM-DD.", ephemeral=True)
            return

        today = datetime.now(argentina_tz).date()
        if query_date > today:
            await interaction.followup.send("`❌` No puedes consultar orales de una fecha futura.", ephemeral=True)
            return
        instructors = db.get_all_instructors()
        data_dia = {}
        for instructor in instructors:
            count = db.get_daily_count(instructor['id'], query_date)
            if count > 0:
                data_dia[str(instructor['id'])] = count

        embed = build_orales_embed(query_date, data_dia, interaction, edit_mode=False)
        # Enviar mensaje y guardar referencia para edición posterior
        msg = await interaction.followup.send(embed=embed, view=discord.ui.View(), ephemeral=True)
        view = OralesView(query_date, interaction, instructors, data_dia, edit_perms=edit_perms, edit_mode=False, message=msg)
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
        instructor_id = interaction.user.id

        if not db.isinstructor(instructor_id):
            await interaction.followup.send("`❌` No estás registrado como un instructor.", ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)
        try:
            uid = int(user_id)
        except ValueError:
            await interaction.followup.send("`❌` El ID debe ser un número válido.", ephemeral=True)
            return

        if db.isinstructor(uid):
            await interaction.followup.send("`❌` No se puede aprobar a un instructor.", ephemeral=True)
            return

        if db.is_blacklisted(uid):
            await interaction.followup.send("`❌` No se puede aprobar a un usuario en la blacklist de orales.", ephemeral=True)
            return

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
            await update_user(int(user_id), interaction.client, interaction.guild.id)
        except Exception as e:
            # Manejo de error por clave primaria duplicada (usuario ya aprobado)
            if "Duplicate entry" in str(e) or "PRIMARY" in str(e) or "UNIQUE" in str(e):
                await interaction.followup.send(
                    f"`❌` El usuario <@{uid}> ya rindió esta semana.",
                    ephemeral=True
                )
            elif "No se puede aprobar:" in str(e):
                await interaction.followup.send(f"`❌` El usuario <@{uid}> ya está registrado como aprobado.", ephemeral=True)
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
        instructor_id = interaction.user.id

        if not db.isinstructor(instructor_id):
            await interaction.followup.send("`❌` No estás registrado como un instructor.", ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)

        # Validar formato de ID
        try:
            uid = int(user_id)
        except ValueError:
            await interaction.followup.send("`❌` El ID debe ser un número válido.", ephemeral=True)
            return

        if db.isinstructor(uid):
            await interaction.followup.send("`❌` No se puede desaprobar a un instructor.", ephemeral=True)
            return

        if db.is_blacklisted(uid):
            await interaction.followup.send("`❌` No se puede desaprobar a un usuario en la blacklist de orales.", ephemeral=True)
            return

        now = datetime.now(argentina_tz)
        log_channel = discord.utils.get(interaction.guild.text_channels, id=REGISTER_CHANNEL_ID)
        failed_channel = discord.utils.get(interaction.guild.text_channels, id=FAILED_CHANNEL_ID)

        try:
            db.oral_fail(uid, instructor_id, note)

            # Obtener la cantidad actualizada
            daily_count = db.get_daily_count(instructor_id, datetime.now(argentina_tz).date())

            # Enviar el corregido al canal de logs
            if log_channel:
                embed = discord.Embed(
                    title="Examen oral",
                    description=f"{interaction.user.mention} tomó el examen oral a <@{user_id}>",
                    color=discord.Color.red()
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
                    f"`❌` <@{uid}> | {uid} \n`Instructor:` <@{instructor_id}>\n`Fecha:` {datetime.now(argentina_tz).strftime('%d/%m/%Y')}\n`Motivo:` {note}"
                )

            # Confirmar al ejecutor
            await interaction.followup.send(
                f"`❌` Usuario <@{uid}> desaprobado correctamente.",
                ephemeral=True
            )
            await update_user(int(user_id), interaction.client, interaction.guild.id)

        except Exception as e:
            if "No se puede aprobar:" in str(e) or "Duplicate Entry" in str(e) or "PRIMARY" in str(e) or "UNIQUE" in str(e):
                await interaction.followup.send(f"`❌` El usuario <@{uid}> ya rindió esta semana.", ephemeral=True)
            else:
                await interaction.followup.send(
                    f"`❌` Error al registrar el desaprobado: {e}",
                    ephemeral=True
                )            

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
        await interaction.response.defer(ephemeral=True)
        if not db.isinstructor(interaction.user.id):
            await interaction.followup.send("`❌` No estás registrado como un instructor", ephemeral=True)
            return
        today = datetime.now(argentina_tz).date()
        count = db.get_daily_count(interaction.user.id, today)
        min_required = db.get_minimum(interaction.user.id)
        if count >= min_required:
            await interaction.followup.send(f"`✅` Ya cumpliste tu mínimo diario: vas {count} orales corregidos", ephemeral=True)
        else:
            diff = min_required - count
            await interaction.followup.send(f"`❌` Todavía no cumpliste tu mínimo diario: te faltan {diff} orales", ephemeral=True)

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
        if not db.isinstructor(interaction.user.id):
            await interaction.followup.send("`❌` No estás registrado como un instructor.", ephemeral=True)
            return

        await interaction.response.defer()

        if not db.isinstructor(user.id):
            await interaction.followup.send(f"{user.mention} no es un instructor!", ephemeral=True)
            return
        
        week = db.get_current_week()
        if week is None:
            await interaction.followup.send("`❌` No hay semana actual", ephemeral=True)
            return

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
            date_str = current_date.strftime("%d/%m")
            
            count = db.get_daily_count(user.id, date.fromisoformat(date_str))

            embed.add_field(
                name=date_str,
                value=f"Orales: {count}",
                inline=True
            )

            current_date += timedelta(days=1)
            
        await interaction.followup.send(embed=embed, ephemeral=True)

    @app_commands.command(
        name="blacklist",
        description="Agrega un usuario a la blacklist de orales"
    )
    @app_commands.checks.has_permissions(ban_members=True)
    async def blacklist(interaction: discord.Interaction, user: discord.User, reason: Optional[str] = ""):
        await interaction.response.defer(ephemeral=True)

        try:
            db.blacklist(user.id, blame=interaction.user.id, reason=reason)
            await interaction.followup.send(f"`✅` Usuario {user.mention} agregado a la blacklist de orales.", ephemeral=True)
            await update_user(user.id, interaction.client, interaction.guild.id)
        except Exception as e:
            await interaction.followup.send(f"`❌` Error al agregar a la blacklist: {e}", ephemeral=True)

    @app_commands.command(
        name="unblacklist",
        description="Quita un usuario de la blacklist de orales"
    )
    @app_commands.checks.has_permissions(ban_members=True)
    async def unblacklist(interaction: discord.Interaction, user: discord.User):
        await interaction.response.defer(ephemeral=True)

        try:
            db.unblacklist(user.id)
            await interaction.followup.send(f"`✅` Usuario {user.mention} removido de la blacklist de orales", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"`❌` Error al remover de la blacklist: {e}", ephemeral=True)

    @app_commands.command(
        name="blacklist_info",
        description="Muestra información de un usuario en la blacklist de orales"
    )
    @app_commands.checks.has_permissions(ban_members=True)
    async def blacklist_info(interaction: discord.Interaction, user: discord.User):
        await interaction.response.defer(ephemeral=True)

        try:
            info = db.is_blacklisted(user.id)
            if info:
                embed = discord.Embed(
                    title=f"Información de {user}",
                    description=f"Usuario en la blacklist de orales",
                    color=discord.Color.red()
                )
                embed.add_field(name="Por", value=f"<@{info['blame']}>", inline=True)
                embed.add_field(name="Fecha", value=date.strptime(info['date'], '%Y-%m-%d').strftime('%d/%m/%Y'), inline=True)
                embed.add_field(name="Razón", value=info['reason'] or "No especificada", inline=False)
                await interaction.followup.send(embed=embed, ephemeral=True)
            else:
                await interaction.followup.send(f"`❌` Usuario {user.mention} no está en la blacklist de orales.", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"`❌` Error al obtener información de la blacklist: {e}", ephemeral=True)

    @app_commands.command(
        name="list_blacklist",
        description="Lista todos los usuarios en la blacklist de orales"
    )
    @app_commands.checks.has_permissions(ban_members=True)
    async def list_blacklist(interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)

        try:
            blacklisted_users = db.get_blacklisted_users()
            if blacklisted_users:
                embed = discord.Embed(
                    title="Usuarios en la blacklist de orales",
                    description="",
                    color=discord.Color.red()
                )
                for user_info in blacklisted_users:
                    user_id = user_info['user_id']
                    user_name = user_info['username']
                    blame_id = user_info['blame']
                    date_added = date.strptime(user_info['date'], '%Y-%m-%d').strftime('%d/%m')
                    reason = user_info['reason'] or "No especificada"
                    embed.add_field(
                        name=f"{user_name}",
                        value=f"<@{user_id}>\nPor: <@{blame_id}>\nFecha: {date_added}\nRazón: {reason}",
                        inline=False
                    )
                await interaction.followup.send(embed=embed, ephemeral=True)
            else:
                await interaction.followup.send("`✅` No hay usuarios en la blacklist de orales.", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"`❌` Error al listar la blacklist: {e}", ephemeral=True)

    # Devolver todos los comandos bajo get_orales_commands
    return [orales, aprobar_oral_cmd, desaprobar_oral_cmd, minimum, userweek, blacklist, unblacklist, list_blacklist, blacklist_info] # type: ignore

def is_valid_time(s):
    try:
        time.fromisoformat(s)
        return True
    except ValueError:
        return False

import inspect
from util.retry import run_with_retry
async def update_user(uid: int, client: discord.Client, guild_id: int):
    guild = await client.fetch_guild(guild_id)
    actions = [guild.get_member, guild.fetch_member, client.get_user, client.fetch_user]

    for action in actions:
        try:
            if inspect.iscoroutinefunction(action):
                user = await run_with_retry(action, uid) # type: ignore
            else:
                user = action(uid)

        except discord.NotFound:
            continue
        except discord.DiscordServerError:
            continue  # si falla incluso con retry, probar siguiente método

        if user:
            break
        
    db.update_users([{'id':user.id, 'username':user.display_name, 'avatar':user.display_avatar.url}]) # type: ignore

## TODO sacar boton finalizar intro cuando se termina la intro 