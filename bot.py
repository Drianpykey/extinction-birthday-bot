import os
import sqlite3
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import discord
from discord import app_commands
from discord.ext import commands, tasks

TOKEN = os.environ["DISCORD_TOKEN"]
GUILD_ID = int(os.getenv("GUILD_ID", "1572611846282809376"))
BIRTHDAY_CHANNEL_ID = int(os.getenv("BIRTHDAY_CHANNEL_ID", "1580521087404343428"))
TIMEZONE = ZoneInfo(os.getenv("TZ", "Africa/Johannesburg"))
DATA_DIR = Path(os.getenv("DATA_DIR", "/data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "birthdays.sqlite3"

intents = discord.Intents.default()
bot = commands.Bot(command_prefix="!", intents=intents)
birthday_group = app_commands.Group(name="birthday", description="Manage your EXTINCTION birthday")


def connect():
    db = sqlite3.connect(DB_PATH)
    db.execute("""CREATE TABLE IF NOT EXISTS birthdays (
        user_id INTEGER PRIMARY KEY,
        month INTEGER NOT NULL,
        day INTEGER NOT NULL,
        year INTEGER NOT NULL,
        updated_at TEXT NOT NULL
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS announcements (
        user_id INTEGER NOT NULL,
        year INTEGER NOT NULL,
        PRIMARY KEY (user_id, year)
    )""")
    db.commit()
    return db


@birthday_group.command(name="set", description="Register your birthday (YYYY-MM-DD)")
@app_commands.describe(birth_date="Your birthday in YYYY-MM-DD format")
async def birthday_set(interaction: discord.Interaction, birth_date: str):
    try:
        parsed = date.fromisoformat(birth_date.strip())
        if parsed > date.today() or parsed.year < 1900:
            raise ValueError
    except ValueError:
        await interaction.response.send_message(
            "Use a valid date in YYYY-MM-DD format, for example 1995-08-24.",
            ephemeral=True,
        )
        return

    with connect() as db:
        db.execute(
            "INSERT INTO birthdays(user_id, month, day, year, updated_at) VALUES(?,?,?,?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET month=excluded.month, day=excluded.day, "
            "year=excluded.year, updated_at=excluded.updated_at",
            (interaction.user.id, parsed.month, parsed.day, parsed.year, datetime.now(TIMEZONE).isoformat()),
        )
    await interaction.response.send_message(
        f"Your birthday is registered as **{parsed.strftime('%d %B')}**. 🎂",
        ephemeral=True,
    )


@birthday_group.command(name="remove", description="Remove your registered birthday")
async def birthday_remove(interaction: discord.Interaction):
    with connect() as db:
        cursor = db.execute("DELETE FROM birthdays WHERE user_id=?", (interaction.user.id,))
    if cursor.rowcount:
        message = "Your birthday registration has been removed."
    else:
        message = "You do not have a registered birthday."
    await interaction.response.send_message(message, ephemeral=True)


@birthday_group.command(name="show", description="Check your registered birthday")
async def birthday_show(interaction: discord.Interaction):
    with connect() as db:
        row = db.execute("SELECT month, day FROM birthdays WHERE user_id=?", (interaction.user.id,)).fetchone()
    if row:
        shown = date(2000, row[0], row[1]).strftime("%d %B")
        message = f"Your registered birthday is **{shown}**."
    else:
        message = "You have not registered a birthday. Use **/birthday set**."
    await interaction.response.send_message(message, ephemeral=True)


bot.tree.add_command(birthday_group)


async def announce_birthdays():
    today = datetime.now(TIMEZONE).date()
    channel = bot.get_channel(BIRTHDAY_CHANNEL_ID)
    if channel is None:
        try:
            channel = await bot.fetch_channel(BIRTHDAY_CHANNEL_ID)
        except discord.NotFound:
            print(f"Birthday channel {BIRTHDAY_CHANNEL_ID} was not found.")
            return
        except discord.Forbidden:
            print("Missing permission to access the birthday channel.")
            return

    with connect() as db:
        rows = db.execute(
            "SELECT user_id FROM birthdays WHERE month=? AND day=?",
            (today.month, today.day),
        ).fetchall()
        for (user_id,) in rows:
            already = db.execute(
                "SELECT 1 FROM announcements WHERE user_id=? AND year=?",
                (user_id, today.year),
            ).fetchone()
            if already:
                continue
            try:
                await channel.send(
                    f"🎉🎂 Happy birthday, <@{user_id}>! Everyone at **EXTINCTION** wishes you an amazing day! 🥳"
                )
                db.execute(
                    "INSERT OR IGNORE INTO announcements(user_id, year) VALUES(?,?)",
                    (user_id, today.year),
                )
                db.commit()
            except discord.Forbidden:
                print("Missing permission to send messages in the birthday channel.")
                return
            except discord.HTTPException as exc:
                print(f"Could not announce birthday for {user_id}: {exc}")


@tasks.loop(minutes=1)
async def birthday_checker():
    now = datetime.now(TIMEZONE)
    if now.hour == 9 and now.minute == 0:
        await announce_birthdays()


@birthday_checker.before_loop
async def before_birthday_checker():
    await bot.wait_until_ready()


@bot.event
async def on_ready():
    guild = discord.Object(id=GUILD_ID)
    bot.tree.copy_global_to(guild=guild)
    synced = await bot.tree.sync(guild=guild)
    print(f"Logged in as {bot.user}; synced {len(synced)} commands to guild {GUILD_ID}.")
    if not birthday_checker.is_running():
        birthday_checker.start()


bot.run(TOKEN)
