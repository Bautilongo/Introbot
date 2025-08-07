# === Imports ===
import discord
from discord import app_commands
from discord.ui import Button, View, Modal, TextInput
from datetime import datetime
from typing import Optional
import pytz

# === Funciones de base de datos ===
from bot.db import get_orales, set_orales, aprobar_oral
# Agregar import para la nueva función de DB
from bot.db import desaprobar_oral, ya_desaprobo_esta_oposicion

# === Configuración de zona horaria (Argentina) ===
argentina_tz = pytz.timezone('America/Argentina/Buenos_Aires')

# ================================
# Componente: Botón para editar orales
# Cuando se clickea, abre un modal para editar
# ================================
class EditOralesButton(Button):
    def __init__(self, user: discord.Member, date_str: str):
        # Le pongo de label el nombre del usuario
        super().__init__(label=user.display_name, style=discord.ButtonStyle.primary)
        self.user = user
        self.date_str = date_str

    async def callback(self, interaction: discord.Interaction):
        # Abre el modal cuando se toca el botón
        modal = EditOralesModal(self.user, self.date_str)
        await interaction.response.send_modal(modal)

# ================================
# Componente: Modal para editar la cantidad de orales
# ================================
class EditOralesModal(Modal, title="Editar cantidad de orales"):
    def __init__(self, user: discord.Member, date_str: str):
        super().__init__()
        self.user = user
        self.date_str = date_str

        # Campo de texto para ingresar la cantidad nueva
        self.add_item(TextInput(label="Nueva cantidad", placeholder="Ej: 3", min_length=1, max_length=3))

    async def on_submit(self, interaction: discord.Interaction):
        try:
            # Validación de entrada
            nueva_cantidad = int(self.children[0].value)
            if nueva_cantidad < 0:
                raise ValueError("La cantidad no puede ser negativa.")

            # Guardo en la base de datos
            set_orales(self.user.id, nueva_cantidad, self.date_str)

            # Notificación privada
            await interaction.response.send_message(
                f"✅ Cantidad de orales corregidos por {self.user.mention} el {self.date_str} actualizada a {nueva_cantidad}.",
                ephemeral=True
            )

            # Log público en canal de log
            log_channel = discord.utils.get(interaction.guild.text_channels, id=1329681518792278037)
            if log_channel:
                log_embed = discord.Embed(
                    title="📝 Edición manual de orales",
                    color=discord.Color.orange()
                )
                log_embed.add_field(name="Usuario", value=self.user.mention, inline=True)
                log_embed.add_field(name="Fecha", value=self.date_str, inline=True)
                log_embed.add_field(name="Nueva cantidad", value=str(nueva_cantidad), inline=True)
                log_embed.set_footer(text=f"Editado por {interaction.user}", icon_url=interaction.user.display_avatar.url)
                await log_channel.send(embed=log_embed)

        except ValueError:
            await interaction.response.send_message("❌ Ingresa un número válido para la cantidad.", ephemeral=True)
        except Exception as e:
            await interaction.response.send_message(f"❌ Error al guardar los cambios: {e}", ephemeral=True)

# ================================
# Slash command: /orales
# Lista cuántos orales corrigió cada ayudante en una fecha
# Permite editar desde botones -> modal
# ================================
def get_orales_command() -> app_commands.Command:
    @app_commands.command(name="orales", description="Ver y editar los orales corregidos por fecha")
    @app_commands.checks.has_permissions(kick_members=True)
    @app_commands.describe(fecha="Fecha en formato YYYY-MM-DD (opcional, por defecto hoy)")
    async def orales(interaction: discord.Interaction, fecha: Optional[str] = None):
        await interaction.response.defer(ephemeral=True)
        

        # Si no se pasa una fecha, uso hoy
        try:
            if fecha:
                fecha_consulta = datetime.strptime(fecha, "%Y-%m-%d").date()
            else:
                fecha_consulta = datetime.now(argentina_tz).date()
        except ValueError:
            await interaction.followup.send("Formato de fecha inválido. Usa YYYY-MM-DD.", ephemeral=True)
            return

        fecha_str = str(fecha_consulta)

        # Filtro los miembros que tienen permisos de kick (ayudantes)
        miembros_permisos = [
            m for m in interaction.guild.members
            if m.guild_permissions.kick_members and not m.bot
        ]

        # Consulto cuántos orales hizo cada uno
        data_dia = {}
        for miembro in miembros_permisos:
            count = get_orales(miembro.id, fecha_str)
            if count > 0:
                data_dia[str(miembro.id)] = count

        # Si nadie hizo nada ese día
        if not data_dia:
            await interaction.followup.send(f"Ningún ayudante corrigió orales el {fecha_str}.", ephemeral=True)
            return

        # Armo el embed con los resultados
        embed = discord.Embed(
            title=f"📚 Orales corregidos - {fecha_str}",
            description="Haz clic en el botón de un usuario para editar su cantidad.",
            color=discord.Color.blurple()
        )

        view = View(timeout=180)  # Vista con botones

        for uid, total in data_dia.items():
            user = interaction.guild.get_member(int(uid))
            if user:
                embed.add_field(
                    name=user.display_name,
                    value=f"<@{uid}> — **{total}** orales",
                    inline=False
                )
                # Agrego botón por usuario
                view.add_item(EditOralesButton(user=user, date_str=fecha_str))

        # Mando embed con los botones de edición
        await interaction.followup.send(embed=embed, view=view, ephemeral=True)

    # Devuelvo el comando listo para registrarlo
    return orales


# ================================
# Slash command: /sync
# Permite sincronizar orales corregidos hoy en caso de que el bot no estuviera en línea al momento del evento a escuchar en counts.py
# ================================

def get_sync_command() -> app_commands.Command:
    @app_commands.command(name="sync", description="Sincroniza los orales corregidos hoy desde los canales de texto")
    @app_commands.checks.has_permissions(kick_members=True)
    async def sync_orales(interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)

        if interaction.user.id != 837880916105232495:
            await interaction.followup.send("❌ No tienes permiso para usar este comando.", ephemeral=True)
            return

        canales_orales = [1329681531626852364, 1329681543156994130]
        canal_log = discord.utils.get(interaction.guild.text_channels, id=1329681518792278037)

        if not canal_log:
            await interaction.followup.send("❌ No se encontró el canal de log.", ephemeral=True)
            return

        hoy = str(datetime.now(argentina_tz).date())
        nuevos_contadores = {}

        for canal_id in canales_orales:
            canal = discord.utils.get(interaction.guild.text_channels, id=canal_id)
            if not canal:
                continue

            mensajes = [m async for m in canal.history(after=datetime.now(argentina_tz).replace(hour=0, minute=0, second=0, microsecond=0), limit=1000)]

            for msg in mensajes:
                if msg.author.bot:
                    continue
                uid = msg.author.id
                nuevos_contadores.setdefault(uid, 0)
                nuevos_contadores[uid] += 1

        for uid, count in nuevos_contadores.items():
            set_orales(uid, count, hoy)

        for uid, count in nuevos_contadores.items():
            actualizado = False
            async for msg in canal_log.history(limit=100):
                if (
                    msg.author == interaction.client.user and
                    f"Orales corregidos de <@{uid}>" in msg.content and
                    msg.created_at.astimezone(argentina_tz).date() == datetime.now(argentina_tz).date()
                ):
                    await msg.edit(content=f"Orales corregidos de <@{uid}>: {count}")
                    actualizado = True
                    break
            if not actualizado:
                await canal_log.send(f"Orales corregidos de <@{uid}>: {count}")

        await interaction.followup.send(f"✅ Orales sincronizados correctamente para hoy ({hoy}).", ephemeral=True)

    return sync_orales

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
            await interaction.followup.send("❌ El ID debe ser un número válido.", ephemeral=True)
            return

        instructor_id = interaction.user.id
        fecha = datetime.now(argentina_tz).date()
        log_channel = discord.utils.get(interaction.guild.text_channels, id=1329681518792278037)
        passed_channel = discord.utils.get(interaction.guild.text_channels, id=1329681531626852364)
        aprobado = False

        try:
            aprobar_oral(uid, instructor_id, fecha)
            aprobado = True
            # Contar y actualizar la cantidad de orales corregidos por el instructor ese día
            cantidad_actual = get_orales(instructor_id, str(fecha))
            nueva_cantidad = cantidad_actual + 1
            set_orales(instructor_id, nueva_cantidad, str(fecha))

            # Actualizar o enviar mensaje de cantidad de orales corregidos en el canal de logs
            if log_channel:
                actualizado = False
                async for msg in log_channel.history(limit=100):
                    if (
                        msg.author == interaction.client.user and
                        f"Orales corregidos de <@{instructor_id}>" in msg.content and
                        msg.created_at.astimezone(argentina_tz).date() == fecha
                    ):
                        await msg.edit(content=f"Orales corregidos de <@{instructor_id}>: {nueva_cantidad}")
                        actualizado = True
                        break
                if not actualizado:
                    await log_channel.send(f"Orales corregidos de <@{instructor_id}>: {nueva_cantidad}")

            if passed_channel:
                await passed_channel.send(
                    f"✅ Usuario <@{uid}> aprobado en el examen oral por <@{instructor_id}> el {fecha}."
                )

            await interaction.followup.send(
                f"✅ Usuario <@{uid}> registrado como aprobado en el examen oral por {interaction.user.mention} el {fecha}.",
                ephemeral=True
            )
        except Exception as e:
            # Manejo de error por clave primaria duplicada (usuario ya aprobado)
            if "Duplicate entry" in str(e) or "PRIMARY" in str(e):
                await interaction.followup.send(
                    f"❌ El usuario <@{uid}> ya está registrado como aprobado.",
                    ephemeral=True
                )
            else:
                await interaction.followup.send(
                    f"❌ Error al registrar el aprobado: {e}",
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
        print("Comando /desaprobar_oral ejecutado")

        try:
            uid = int(user_id)
        except ValueError:
            await interaction.followup.send("❌ El ID debe ser un número válido.", ephemeral=True)
            return

        # Validar que la nota no esté vacía o solo espacios
        if not note or not note.strip():
            await interaction.followup.send("❌ Debes ingresar un motivo o nota para el desaprobado.", ephemeral=True)
            return
        
        # Verificar si ya está aprobado
        if ya_aprobado(uid):
            await interaction.followup.send(
                f"❌ El usuario <@{uid}> ya está aprobado y no puede ser desaprobado.",
                ephemeral=True
                
            )
            print("Pasó el chequeo de aprobado")
            return

        instructor_id = interaction.user.id
        fecha = datetime.now(argentina_tz)
        log_channel = discord.utils.get(interaction.guild.text_channels, id=1329681518792278037)
        failed_channel = discord.utils.get(interaction.guild.text_channels, id=1329681543156994130)

        # Verificar si ya desaprobó en esta oposición
        if ya_desaprobo_esta_oposicion(uid, fecha):
            await interaction.followup.send(
                f"❌ El usuario <@{uid}> ya fue desaprobado en esta oposición ({fecha.date()}). Debe esperar a la próxima.",
                ephemeral=True
            )
            print("Pasó el chequeo de ya desaprobado")
            return

        try:
            print("Intentando desaprobar:", uid, instructor_id, fecha.date(), note)
            desaprobar_oral(uid, instructor_id, fecha.date(), note)
            print("Desaprobación registrada correctamente")
            # Sumar uno a los exámenes corregidos del instructor
            cantidad_actual = get_orales(instructor_id, str(fecha.date()))
            nueva_cantidad = cantidad_actual + 1
            set_orales(instructor_id, nueva_cantidad, str(fecha.date()))

            # Actualizar o enviar mensaje de cantidad de orales corregidos en el canal de logs
            if log_channel:
                actualizado = False
                async for msg in log_channel.history(limit=100):
                    if (
                        msg.author == interaction.client.user and
                        f"Orales corregidos de <@{instructor_id}>" in msg.content and
                        msg.created_at.astimezone(argentina_tz).date() == fecha
                    ):
                        await msg.edit(content=f"Orales corregidos de <@{instructor_id}>: {nueva_cantidad}")
                        actualizado = True
                        break
                if not actualizado:
                    await log_channel.send(f"Orales corregidos de <@{instructor_id}>: {nueva_cantidad}")
                
            if failed_channel:
                await failed_channel.send(
                    f"❌ Usuario <@{uid}> desaprobó el examen oral por <@{instructor_id}> el {fecha.date()}.\nMotivo: {note}"
                )
            await interaction.followup.send(
                f"❌ Usuario <@{uid}> desaprobó el correctamente.",
                ephemeral=True
            )
        except Exception as e:
            await interaction.followup.send(
                f"❌ Error al registrar el desaprobado: {e}",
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



# No hay eventos en este archivo, solo comandos y clases.

# Al final del archivo, exportar el nuevo comando para ser registrado en main.py
# (o agrégalo donde se registran los comandos en tu setup_hook)
