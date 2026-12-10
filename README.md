# EXTINCTION Birthday Bot

A standalone Discord birthday bot for the EXTINCTION server.

## Commands
- `/birthday set YYYY-MM-DD` — privately register or update your birthday.
- `/birthday show` — privately view your saved birthday.
- `/birthday remove` — privately remove your birthday.

The bot posts birthday wishes in the configured birthday channel at 09:00 South African time. Birthday records are stored in SQLite.

## Railway variables
- `DISCORD_TOKEN` — token for this separate Discord bot application.
- `GUILD_ID` — EXTINCTION server ID (defaults to the configured server).
- `BIRTHDAY_CHANNEL_ID` — birthday announcement channel ID.
- `TZ` — defaults to `Africa/Johannesburg`.
- `DATA_DIR` — defaults to `/data`; attach a Railway volume at `/data` to preserve registrations across redeploys.

## Discord permissions
Invite the bot to the server with View Channels, Send Messages, and Use Application Commands. It does not need Administrator permission.
