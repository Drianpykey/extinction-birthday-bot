import os
import sqlite3
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import discord
from discord import app_commands
from discord.ext import commands, tasks

TOKEN = os.environ["DISCORD_TOKEN"]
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
    db.execute("""CREATE TABLE IF NOT EXISTS reminders (
        user_id INTEGER NOT NULL,
        year INTEGER NOT NULL,
        PRIMARY KEY (user_id, year)
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS scheduled_deletions (
        message_id INTEGER PRIMARY KEY,
        channel_id INTEGER NOT NULL,
        delete_at TEXT NOT NULL
    )""")
    db.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    db.commit()
    return db


@birthday_group.command(name="set", description="Register your birthday (YYYY-MM-DD)")
@app_commands.describe(birth_date="Your birthday in YYYY-MM-DD format")
async def birthday_set(interaction: discord.Interaction, birth_date: str):
    try:
        raw_date = birth_date.strip()
        if len(raw_date) != 10 or raw_date[4] != "-" or raw_date[7] != "-":
            raise ValueError
        parsed = date.fromisoformat(raw_date)
        if parsed > datetime.now(TIMEZONE).date() or parsed.year < 1900:
            raise ValueError
    except ValueError:
        await interaction.response.send_message(
            "❌ Invalid date format. Please use **YYYY-MM-DD** (year-month-day), for example **1986-12-11**.",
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
        f"Your birthday is registered as **{parsed.strftime('%d %B')}**. 🎂", ephemeral=True
    )


@birthday_group.command(name="remove", description="Remove your registered birthday")
async def birthday_remove(interaction: discord.Interaction):
    with connect() as db:
        cursor = db.execute("DELETE FROM birthdays WHERE user_id=?", (interaction.user.id,))
    message = "Your birthday registration has been removed." if cursor.rowcount else "You do not have a registered birthday."
    await interaction.response.send_message(message, ephemeral=True)


@birthday_group.command(name="show", description="Check your registered birthday")
async def birthday_show(interaction: discord.Interaction):
    with connect() as db:
        row = db.execute("SELECT month, day FROM birthdays WHERE user_id=?", (interaction.user.id,)).fetchone()
    message = f"Your registered birthday is **{date(2000, row[0], row[1]).strftime('%d %B')}**." if row else "You have not registered a birthday. Use **/birthday set**."
    await interaction.response.send_message(message, ephemeral=True)


bot.tree.add_command(birthday_group)

class BirthdayModal(discord.ui.Modal, title="Register your birthday"):
    birth_date = discord.ui.TextInput(
        label="Your date of birth (YYYY-MM-DD)",
        placeholder="YYYY-MM-DD (e.g. 1986-12-11)",
        max_length=10,
        required=True,
    )

    async def on_submit(self, interaction: discord.Interaction):
        try:
            raw_date = str(self.birth_date).strip()
            if len(raw_date) != 10 or raw_date[4] != "-" or raw_date[7] != "-":
                raise ValueError
            parsed = date.fromisoformat(raw_date)
            if parsed > datetime.now(TIMEZONE).date() or parsed.year < 1900:
                raise ValueError
        except ValueError:
            await interaction.response.send_message(
                "❌ Invalid date format. Please use **YYYY-MM-DD** (year-month-day), for example **1986-12-11**.",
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
            f"🎂 Your birthday has been saved as **{parsed.strftime('%d %B')}**!", ephemeral=True
        )


class BirthdayListView(discord.ui.View):
    def __init__(self, rows, page=0):
        # Keep the pagination controls alive for as long as the bot process runs.
        # Explicit custom IDs are required for a persistent Discord view.
        super().__init__(timeout=None)
        self.rows = rows
        self.page = page
        self.page_size = 15
        self.update_buttons()

    def make_embed(self):
        start = self.page * self.page_size
        page_rows = self.rows[start:start + self.page_size]
        lines = [
            f"* {member_name} {date(2000, month, day).strftime('%d %B')}"
            for member_name, month, day in page_rows
        ]
        total_pages = max(1, (len(self.rows) + self.page_size - 1) // self.page_size)
        description = "\n".join(lines) if lines else "No birthdays have been registered yet."
        return discord.Embed(
            title="🎂 EXTINCTION — Member Birthdays",
            description=description,
            color=discord.Color.gold(),
        ).set_footer(text=f"{len(self.rows)} registered members • Page {self.page + 1}/{total_pages}")

    def update_buttons(self):
        total_pages = max(1, (len(self.rows) + self.page_size - 1) // self.page_size)
        self.previous_page.disabled = self.page <= 0
        self.next_page.disabled = self.page >= total_pages - 1

    @discord.ui.button(label="Previous", emoji="⬅️", style=discord.ButtonStyle.secondary, custom_id="extinction_birthday:list:previous")
    async def previous_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        # Acknowledge immediately so Discord never times out the interaction.
        await interaction.response.defer()
        self.page = max(0, self.page - 1)
        self.update_buttons()
        await interaction.edit_original_response(embed=self.make_embed(), view=self)

    @discord.ui.button(label="Next", emoji="➡️", style=discord.ButtonStyle.secondary, custom_id="extinction_birthday:list:next")
    async def next_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        # Acknowledge immediately so Discord never times out the interaction.
        await interaction.response.defer()
        total_pages = max(1, (len(self.rows) + self.page_size - 1) // self.page_size)
        self.page = min(total_pages - 1, self.page + 1)
        self.update_buttons()
        await interaction.edit_original_response(embed=self.make_embed(), view=self)

    @discord.ui.button(label="Close", emoji="✖️", style=discord.ButtonStyle.danger, custom_id="extinction_birthday:list:close")
    async def close_list(self, interaction: discord.Interaction, button: discord.ui.Button):
        # Defer first; deletion can take longer than Discord's 3-second deadline.
        await interaction.response.defer()
        await interaction.delete_original_response()


class BirthdayPanel(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Set My Birthday", style=discord.ButtonStyle.primary,
        emoji="🎂", custom_id="extinction_birthday:set"
    )
    async def set_birthday(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(BirthdayModal())

    @discord.ui.button(
        label="View My Birthday", style=discord.ButtonStyle.secondary,
        emoji="📅", custom_id="extinction_birthday:show"
    )
    async def show_birthday(self, interaction: discord.Interaction, button: discord.ui.Button):
        with connect() as db:
            row = db.execute("SELECT month, day FROM birthdays WHERE user_id=?", (interaction.user.id,)).fetchone()
        if row:
            result = f"Your registered birthday is **{date(2000, row[0], row[1]).strftime('%d %B')}**."
        else:
            result = "You haven't registered a birthday yet. Click **Set My Birthday**."
        await interaction.response.send_message(result, ephemeral=True)

    @discord.ui.button(
        label="View All Birthdays", style=discord.ButtonStyle.success,
        emoji="📋", custom_id="extinction_birthday:all"
    )
    async def view_all_birthdays(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=False)
        with connect() as db:
            rows = db.execute(
                "SELECT user_id, month, day FROM birthdays ORDER BY month, day, user_id"
            ).fetchall()
        named_rows = []
        for user_id, month, day in rows:
            member = interaction.guild.get_member(user_id) if interaction.guild else None
            if member is None and interaction.guild:
                try:
                    member = await interaction.guild.fetch_member(user_id)
                except (discord.NotFound, discord.HTTPException):
                    member = None
            member_name = member.display_name if member else f"Former member ({user_id})"
            named_rows.append((member_name, month, day))
        view = BirthdayListView(named_rows)
        message = await interaction.followup.send(
            embed=view.make_embed(), view=view, ephemeral=False, wait=True
        )
        # Bind this persistent view to its message so it remains interactive
        # beyond the old 180-second timeout.
        bot.add_view(view, message_id=message.id)

    @discord.ui.button(
        label="Remove My Birthday", style=discord.ButtonStyle.danger,
        emoji="🗑️", custom_id="extinction_birthday:remove"
    )
    async def remove_birthday(self, interaction: discord.Interaction, button: discord.ui.Button):
        with connect() as db:
            cursor = db.execute("DELETE FROM birthdays WHERE user_id=?", (interaction.user.id,))
        result = "Your birthday registration has been removed." if cursor.rowcount else "You don't have a registered birthday."
        await interaction.response.send_message(result, ephemeral=True)


async def ensure_birthday_panel():
    channel = bot.get_channel(BIRTHDAY_CHANNEL_ID) or await bot.fetch_channel(BIRTHDAY_CHANNEL_ID)
    with connect() as db:
        row = db.execute("SELECT value FROM settings WHERE key='panel_message_id'").fetchone()
    if row:
        try:
            message = await channel.fetch_message(int(row[0]))
            await message.edit(view=BirthdayPanel())
            return
        except (discord.NotFound, discord.Forbidden, ValueError):
            pass
    message = await channel.send(
        "**🎂 EXTINCTION BIRTHDAYS**\nClick **Set My Birthday** below to register your birthday. "
        "Your date is private; only the birthday announcement is shared with the server.",
        view=BirthdayPanel(),
    )
    with connect() as db:
        db.execute(
            "INSERT INTO settings(key, value) VALUES('panel_message_id', ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (str(message.id),),
        )



async def announce_birthdays():
    today = datetime.now(TIMEZONE).date()
    tomorrow = today + __import__("datetime").timedelta(days=1)
    try:
        channel = bot.get_channel(BIRTHDAY_CHANNEL_ID) or await bot.fetch_channel(BIRTHDAY_CHANNEL_ID)
    except (discord.NotFound, discord.Forbidden) as exc:
        print(f"Cannot access birthday channel {BIRTHDAY_CHANNEL_ID}: {exc}")
        return
    with connect() as db:
        upcoming = db.execute("SELECT user_id FROM birthdays WHERE month=? AND day=?", (tomorrow.month, tomorrow.day)).fetchall()
        for (user_id,) in upcoming:
            if not db.execute("SELECT 1 FROM reminders WHERE user_id=? AND year=?", (user_id, today.year)).fetchone():
                try:
                    await channel.send(f"🎂 **Birthday tomorrow!** Everyone at **EXTINCTION** get ready to wish <@{user_id}> an amazing birthday! 🎉")
                    db.execute("INSERT OR IGNORE INTO reminders(user_id, year) VALUES(?,?)", (user_id, today.year))
                    db.commit()
                except discord.Forbidden:
                    print("Missing permission to send reminders in the birthday channel.")
                    return
                except discord.HTTPException as exc:
                    print(f"Could not send birthday reminder for {user_id}: {exc}")
        rows = db.execute("SELECT user_id FROM birthdays WHERE month=? AND day=?", (today.month, today.day)).fetchall()
        for (user_id,) in rows:
            birthday_text = (
                f"🎉🎂 **HAPPY BIRTHDAY, <@{user_id}>!** 🎂🎉\n\n"
                f"Today is yours — stand tall and own your story,\n"
                f"May every new step bring purpose and glory.\n"
                f"May courage guide you when the road is long,\n"
                f"May hope keep you steady and your spirit strong.\n"
                f"From everyone at **EXTINCTION** — keep rising, keep shining, and enjoy your day! 🥳"
            )
            already_announced = db.execute(
                "SELECT 1 FROM announcements WHERE user_id=? AND year=?", (user_id, today.year)
            ).fetchone()
            try:
                if already_announced:
                    scheduled = db.execute(
                        "SELECT message_id FROM scheduled_deletions WHERE channel_id=?",
                        (channel.id,),
                    ).fetchall()
                    updated_existing = False
                    for (message_id,) in scheduled:
                        try:
                            previous_message = await channel.fetch_message(message_id)
                        except discord.NotFound:
                            continue
                        if f"<@{user_id}>" in previous_message.content and "Happy birthday" in previous_message.content:
                            await previous_message.edit(content=birthday_text)
                            updated_existing = True
                            break
                    if not updated_existing:
                        print(f"Could not find the existing birthday announcement to update for {user_id}.")
                    continue

                birthday_message = await channel.send(birthday_text)
                delete_at = datetime.now(TIMEZONE) + __import__("datetime").timedelta(days=2)
                db.execute(
                    "INSERT OR REPLACE INTO scheduled_deletions(message_id, channel_id, delete_at) VALUES(?,?,?)",
                    (birthday_message.id, channel.id, delete_at.isoformat()),
                )
                db.execute("INSERT OR IGNORE INTO announcements(user_id, year) VALUES(?,?)", (user_id, today.year))
                db.commit()
            except discord.Forbidden:
                print("Missing permission to send birthday announcements in the birthday channel.")
                return
            except discord.HTTPException as exc:
                print(f"Could not announce birthday for {user_id}: {exc}")


@tasks.loop(minutes=1)
async def birthday_checker():
    await announce_birthdays()
    now = datetime.now(TIMEZONE)
    with connect() as db:
        expired = db.execute(
            "SELECT message_id, channel_id FROM scheduled_deletions WHERE delete_at<=?",
            (now.isoformat(),),
        ).fetchall()
        for message_id, channel_id in expired:
            try:
                target_channel = bot.get_channel(channel_id) or await bot.fetch_channel(channel_id)
                message = await target_channel.fetch_message(message_id)
                await message.delete()
            except discord.NotFound:
                pass
            except (discord.Forbidden, discord.HTTPException) as exc:
                print(f"Could not delete expired birthday message {message_id}: {exc}")
                continue
            db.execute("DELETE FROM scheduled_deletions WHERE message_id=?", (message_id,))
        db.commit()


@birthday_checker.before_loop
async def before_birthday_checker():
    await bot.wait_until_ready()


@bot.event
async def on_ready():
    bot.add_view(BirthdayPanel())
    try:
        await ensure_birthday_panel()
        print("Birthday registration panel is ready.")
    except Exception as exc:
        print(f"Could not create birthday panel: {exc}")
    guild = discord.Object(id=int(os.getenv("GUILD_ID", "1572611846282809376")))
    bot.tree.copy_global_to(guild=guild)
    synced = await bot.tree.sync(guild=guild)
    bot.tree.clear_commands(guild=None)
    await bot.tree.sync()
    print(f"Logged in as {bot.user}; synced {len(synced)} commands to EXTINCTION.")
    if not birthday_checker.is_running():
        birthday_checker.start()


bot.run(TOKEN)
