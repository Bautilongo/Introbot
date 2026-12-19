import inspect
from util.retry import run_with_retry
import discord
import bot.db as db

async def update_users_db(client, guild_id):
    db_users = db.get_users()   # usuarios existentes en DB
    updated_users = []          # lista nueva
    guild = await client.fetch_guild(guild_id)

    actions = [guild.get_member, guild.fetch_member, client.get_user, client.fetch_user]

    for u in db_users:
        uid = u["id"]
        user = None

        for action in actions:
            try:
                if inspect.iscoroutinefunction(action):
                    user = await run_with_retry(action, uid)
                else:
                    user = action(uid)

            except discord.NotFound:
                continue
            except discord.DiscordServerError:
                continue  # si falla incluso con retry, probar siguiente método

            if user:
                break

        if user:
            updated_users.append({
                "id": user.id,
                "username": user.display_name,
                "avatar": user.display_avatar.url
            })

    print("updateando...")
    db.update_users(updated_users)
    db.update_instructors()
