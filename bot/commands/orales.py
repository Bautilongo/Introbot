# === Imports ===
import discord
from discord import app_commands
from discord.ui import Button, View, Modal, TextInput
from datetime import datetime, timedelta
from typing import Optional
from dotenv import load_dotenv
import os
import pytz

# === Cargar el id de los canales para el feedback al aprobar o desaprobar a un usuario ===
load_dotenv()
PASSED_CHANNEL_ID = int(os.getenv("PASSED_CHANNEL_ID"))
FAILED_CHANNEL_ID = int(os.getenv("FAILED_CHANNEL_ID"))
REGISTER_CHANNEL_ID = int(os.getenv("REGISTER_CHANNEL_ID"))

# === Funciones de base de datos ===
from ..db import get_daily_count, set_daily_count, oral_pass, oral_fail, already_sat_this_week, already_sat_this_week_set, set_current_week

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
        self.parent_view = parent_view

        # Campo de texto para ingresar la cantidad nueva
        self.add_item(TextInput(label="Nueva cantidad", placeholder="Ej: 3", min_length=1, max_length=3))

    async def on_submit(self, interaction: discord.Interaction):
        try:
            # Validación de entrada
            nueva_cantidad = int(self.children[0].value)
            if nueva_cantidad < 0:
                raise ValueError("La cantidad no puede ser negativa.")

            # Guardo en la base de datos
            set_daily_count(self.user.id, nueva_cantidad, self.date_str)

            # Notificación privada
            await interaction.response.send_message(
                f"✅ Cantidad de orales corregidos por {self.user.mention} el {self.date_str} actualizada a {nueva_cantidad}.",
                ephemeral=True
            )

            # Log público en canal de log
            cmd_channel = discord.utils.get(interaction.guild.text_channels, id=1329621441142067301)
            if cmd_channel:
                log_embed = discord.Embed(
                    title="📝 Edición manual de orales",
                    color=discord.Color.orange()
                )
                log_embed.add_field(name="Usuario", value=self.user.mention, inline=True)
                log_embed.add_field(name="Fecha", value=self.date_str, inline=True)
                log_embed.add_field(name="Nueva cantidad", value=str(nueva_cantidad), inline=True)
                log_embed.set_footer(text=f"Editado por {interaction.user}", icon_url=interaction.user.display_avatar.url)
                await cmd_channel.send(embed=log_embed)

            # Actualizar el mensaje original del embed si existe
            if self.parent_view and self.parent_view.message:
                # Recalcular los datos y actualizar el embed
                miembros_permisos = self.parent_view.miembros_permisos
                data_dia = {}
                for miembro in miembros_permisos:
                    count = get_daily_count(miembro.id, self.date_str)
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
# Slash command: /orales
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
            count = get_daily_count(miembro.id, fecha_str)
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
    fecha_str = str(fecha)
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

def get_orales_command() -> app_commands.Command:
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

        fecha_str = str(fecha_consulta)
        miembros_permisos = [
            m for m in interaction.guild.members
            if m.guild_permissions.kick_members and not m.bot
        ]
        data_dia = {}
        for miembro in miembros_permisos:
            count = get_daily_count(miembro.id, fecha_str)
            if count > 0:
                data_dia[str(miembro.id)] = count

        embed = build_orales_embed(fecha_consulta, data_dia, interaction, edit_mode=False)
        # Enviar mensaje y guardar referencia para edición posterior
        # Cambia view=None por view=discord.ui.View() para evitar el error
        msg = await interaction.followup.send(embed=embed, view=discord.ui.View(), ephemeral=True)
        view = OralesView(fecha_consulta, interaction, miembros_permisos, data_dia, edit_mode=False, message=msg)
        await msg.edit(view=view)

    # Devuelvo el comando listo para registrarlo
    return orales


# ================================
# Slash command: /aprobar_oral
# Registra que un usuario pasó el examen oral
# ================================

def get_aprobar_oral_command() -> app_commands.Command:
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
        fecha = str(datetime.now(argentina_tz).date())
        log_channel = discord.utils.get(interaction.guild.text_channels, id=REGISTER_CHANNEL_ID)
        passed_channel = discord.utils.get(interaction.guild.text_channels, id=PASSED_CHANNEL_ID)
        aprobado = False

        try:
            oral_pass(uid, instructor_id, fecha)
            aprobado = True
            # Contar y actualizar la cantidad de orales corregidos por el instructor ese día
            cantidad_actual = get_daily_count(instructor_id, str(fecha))
            nueva_cantidad = cantidad_actual + 1
            set_daily_count(instructor_id, nueva_cantidad, str(fecha))

            # Actualizar o enviar mensaje de cantidad de orales corregidos en el canal de logs
            if log_channel:
                actualizado = False
                async for msg in log_channel.history(limit=100):
                    if (
                        msg.author == interaction.client.user and
                        f"Orales corregidos de <@{instructor_id}>" in msg.content and
                        # FIX: fecha ya es date, no llamar .date()
                        msg.created_at.astimezone(argentina_tz).date() == fecha
                    ):
                        await msg.edit(content=f"Orales corregidos de <@{instructor_id}>: {nueva_cantidad}")
                        actualizado = True
                        break
                if not actualizado:
                    await log_channel.send(f"Orales corregidos de <@{instructor_id}>: {nueva_cantidad}")

            if passed_channel:
                await passed_channel.send(
                    f"`✅` <@{uid}>\n`Instructor:` <@{instructor_id}>\n`Fecha:` {fecha}."
                )

            await interaction.followup.send(
                f"`✅` <@{uid}> aprobado correctamente",
                ephemeral=True
            )
        except Exception as e:
            # Manejo de error por clave primaria duplicada (usuario ya aprobado)
            if "Duplicate entry" in str(e) or "PRIMARY" in str(e):
                await interaction.followup.send(
                    f"`❌` El usuario <@{uid}> ya está registrado como aprobado.",
                    ephemeral=True
                )
            else:
                await interaction.followup.send(
                    f"`❌` Error al registrar el aprobado: {e}",
                    ephemeral=True  
                )

    return aprobar_oral_cmd

# ================================
# Slash command: /desaprobar_oral
# Registra que un usuario desaprobó el examen oral
# ================================
def get_desaprobar_oral_command() -> app_commands.Command:
    @app_commands.command(
        name="desaprobar_oral",
        description="Registra que un usuario desaprobó el examen oral"
    )
    @app_commands.checks.has_permissions(kick_members=True)
    @app_commands.describe(user_id="Discord ID del usuario desaprobado", note="Motivo o nota (obligatorio)")
    async def desaprobar_oral_cmd(interaction: discord.Interaction, user_id: str, note: str):
        await interaction.response.defer(ephemeral=True)
        print("[DEBUG] Comando /desaprobar_oral ejecutado")

        # Validar formato de ID
        try:
            uid = int(user_id)
        except ValueError:
            await interaction.followup.send("`❌` El ID debe ser un número válido.", ephemeral=True)
            return

        # Validar que la nota no esté vacía
        if not note.strip():
            await interaction.followup.send("`❌` Debes ingresar un motivo o nota para el desaprobado.", ephemeral=True)
            return

        # Evitar desaprobar a un usuario ya aprobado
        if ya_aprobado(uid):
            await interaction.followup.send(
                f"`❌` <@{uid}> ya está aprobado y no puede ser desaprobado.",
                ephemeral=True
            )
            print("[DEBUG] Usuario ya aprobado, operación cancelada")
            return

        instructor_id = interaction.user.id
        fecha = datetime.now(argentina_tz).date()
        log_channel = discord.utils.get(interaction.guild.text_channels, id=REGISTER_CHANNEL_ID)
        failed_channel = discord.utils.get(interaction.guild.text_channels, id=FAILED_CHANNEL_ID)

        # Verificar si ya desaprobó en esta oposición
        if ya_desaprobo_esta_oposicion(uid, fecha):
            await interaction.followup.send(
                f"`❌` <@{uid}> ya desaprobó en estas oposiciones ({fecha}). Debe esperar a las próximas.",
                ephemeral=True
            )
            return

        try:
            # Registrar desaprobación y sumar 1 oral corregido (solo una vez, en la función de db)
            print(f"[DEBUG] Registrando desaprobación: uid={uid}, instructor={instructor_id}, fecha={fecha}, nota='{note}'")
            oral_fail(uid, instructor_id, fecha, note)

            # Obtener la cantidad actualizada (NO volver a sumar aquí)
            cantidad_actual = get_daily_count(instructor_id, str(fecha))

            # Actualizar o enviar mensaje en canal de logs
            if log_channel:
                actualizado = False
                async for msg in log_channel.history(limit=100):
                    if (
                        msg.author == interaction.client.user and
                        f"Orales corregidos de <@{instructor_id}>" in msg.content and
                        msg.created_at.astimezone(argentina_tz).date() == fecha
                    ):
                        await msg.edit(content=f"Orales corregidos de <@{instructor_id}>: {cantidad_actual}")
                        actualizado = True
                        print("[DEBUG] Mensaje de log actualizado")
                        break
                if not actualizado:
                    await log_channel.send(f"Orales corregidos de <@{instructor_id}>: {cantidad_actual}")
                    print("[DEBUG] Mensaje de log enviado nuevo")

            # Notificar en canal de desaprobados
            if failed_channel:
                await failed_channel.send(
                    f"`❌` <@{uid}> | {uid} \n`Instructor:` <@{instructor_id}>\n`Fecha:` {fecha}.\n`Motivo:` {note}"
                )
                print("[DEBUG] Mensaje enviado a canal de desaprobados")

            # Confirmar al ejecutor
            await interaction.followup.send(
                f"`❌` Usuario <@{uid}> desaprobado correctamente.",
                ephemeral=True
            )

        except Exception as e:
            print(f"[ERROR] {e}")
            await interaction.followup.send(
                f"`❌` Error al registrar el desaprobado: {e}",
                ephemeral=True
            )

    return desaprobar_oral_cmd

# ================================
# Funciones auxiliares
# ================================
def get_oposicion(fecha: datetime) -> int:
    day = fecha.day
    if 1 <= day <= 7:
        return 1
    elif 12 <= day <= 19:
        return 2
    elif 24 <= day <= 28:
        return 3
    return None

def get_oposicion_range(fecha: datetime):
    oposicion = get_oposicion(fecha)
    year = fecha.year
    month = fecha.month
    if oposicion == 1:
        return datetime(year, month, 1).date(), datetime(year, month, 7).date()
    elif oposicion == 2:
        return datetime(year, month, 12).date(), datetime(year, month, 19).date()
    elif oposicion == 3:
        return datetime(year, month, 24).date(), datetime(year, month, 28).date()
    return None, None

def ya_desaprobo_esta_oposicion(user_id: int, fecha: datetime) -> bool:
    from bot.db import get_connection
    start_date, end_date = get_oposicion_range(fecha)
    if not start_date or not end_date:
        return False
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT 1 FROM failed WHERE user_id = %s AND date BETWEEN %s AND %s LIMIT 1",
        (user_id, start_date, end_date)
    )
    result = cursor.fetchone()
    cursor.close()
    conn.close()
    return result is not None

def ya_aprobado(user_id: int) -> bool:
    from bot.db import get_connection
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT 1 FROM passed WHERE user_id = %s LIMIT 1", (user_id,))
        result = cursor.fetchone()
        return result is not None
    finally:
        cursor.close()
        conn.close()

# ================================
# Slash command: /opos
# Inicia las oposiciones de manera limpia
# ================================
def get_opos_command() -> app_commands.Command:
    @app_commands.command(
        name="iniciar_oposiciones",
        description="Inicia las oposiciones de manera limpia"
    )
    @app_commands.checks.has_permissions(ban_members=True)              # SOLO SE PUEDE USAR SI EL USUARIO TIENE PERMISOS PARA BANEAR USUARIOS
    # @app_commands.describe()   # LA IDEA ES QUE SOLO LAS PERSONAS CON MAYOR RANGO LO PUEDAN HACER, HAY QUE AJUSTARLO A LOS PERMISOS DE CADA GUILD
    async def opos(interaction: discord.Interaction, inicio: str, final: str):
        await interaction.response.defer()
        try:
            set_current_week(inicio, final)
            await interaction.followup.send("Se iniciaron las opos correctamente")
        except ValueError as e:
            await interaction.followup.send(f"No pudieron iniciarse las opos: {e}")
            
    return opos




# No hay eventos en este archivo, solo comandos y clases.

# Al final del archivo, exportar el nuevo comando para ser registrado en main.py
# (o agrégalo donde se registran los comandos en tu setup_hook)
