# === Imports ===
import discord
from discord import app_commands
from discord.ui import Button, View, Modal, TextInput
from datetime import datetime
from typing import Optional
import pytz

# === Funciones de base de datos ===
from bot.db import get_orales, set_orales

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
            log_channel = discord.utils.get(interaction.guild.text_channels, id=1277766059788603432)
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
