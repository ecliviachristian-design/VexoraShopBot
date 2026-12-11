# Professional Discord Game Shop Bot

## Features
- `/shop` - list available game items and prices
- `/buy` - place an order and reserve stock
- `/myorders` - view your recent orders privately
- `/additem` - add a product (Manage Server permission required)
- `/restock` - add stock (Manage Server permission required)
- `/orders` - view pending orders (admin only)
- `/complete` - mark an order completed (admin only)
- `/cancel` - cancel a pending order and return stock (admin only)

Prices are displayed in Philippine pesos (PHP). Payments and item delivery are handled manually by your staff.

## Setup
1. Install Python 3.10 or newer.
2. Create a Discord application and add a bot in the Discord Developer Portal.
3. Enable the `applications.commands` scope when inviting it to your server.
4. Give it permission to send messages and embed links.
5. Copy `.env.example` to `.env` and paste your bot token into `DISCORD_BOT_TOKEN`.
6. Optional: set `GUILD_ID` to your test server ID for faster command syncing.
7. Install dependencies:
   `pip install -r requirements.txt`
8. Start the bot:
   `python bot.py`

## First use
1. Run `/additem` to add your first game item.
2. Customers use `/shop` and `/buy`.
3. Staff use `/orders`, then `/complete` or `/cancel`.

## Important security notes
- Never share your bot token or upload your `.env` file.
- If the token is exposed, reset it in the Discord Developer Portal.
- Do not ask customers for game passwords, one-time login codes, session tokens, or account recovery details.
- Confirm that your game and platform allow the items or transfers you sell.
- Back up `shop.db` regularly.
