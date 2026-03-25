import asyncio
import discord
import inspect

async def run_with_retry(func, *args, retries=3, base_delay=1, **kwargs):
    for attempt in range(retries):
        try:
            if inspect.iscoroutinefunction(func):
                return await func(*args, **kwargs)
            else:
                return func(*args, **kwargs)

        except discord.HTTPException as e:
            # Rate limit o errores HTTP de Discord
            if e.status == 429:
                retry_after = getattr(e, "retry_after", None)
                wait_time = retry_after if retry_after else base_delay * (2 ** attempt)
                print(f"[Retry] Rate limited. Esperando {wait_time:.2f}s...")
                await asyncio.sleep(wait_time)
            else:
                # otros errores HTTP
                if attempt == retries - 1:
                    raise
                await asyncio.sleep(base_delay * (2 ** attempt))

        except discord.DiscordServerError:
            # errores 5xx de Discord
            if attempt == retries - 1:
                raise
            wait_time = base_delay * (2 ** attempt)
            print(f"[Retry] Discord server error. Reintentando en {wait_time}s...")
            await asyncio.sleep(wait_time)

        except Exception:
            # cualquier otro error → no tiene sentido retry
            raise