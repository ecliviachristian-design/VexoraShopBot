"""
Professional Discord Game Shop Bot
Features:
- /shop: browse available game items
- /buy: place an order and reserve stock
- /myorders: view your recent orders
- /additem: admin adds a new item
- /restock: admin adds stock
- /orders: admin views pending orders
- /complete: admin marks an order completed
- /cancel: admin cancels an order and returns reserved stock

Payments are handled manually. Never ask customers to send passwords, login codes,
session tokens, or other account credentials.
"""

import os
import sqlite3
from datetime import datetime, timezone

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("DISCORD_BOT_TOKEN")
GUILD_ID = os.getenv("GUILD_ID")  # Optional: faster command updates in one test server
DB_PATH = os.getenv("DATABASE_PATH", "shop.db")

intents = discord.Intents.default()
bot = commands.Bot(command_prefix="!", intents=intents)


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def setup_database():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL COLLATE NOCASE UNIQUE,
                description TEXT NOT NULL,
                price REAL NOT NULL CHECK(price >= 0),
                stock INTEGER NOT NULL DEFAULT 0 CHECK(stock >= 0),
                active INTEGER NOT NULL DEFAULT 1
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                item_id INTEGER NOT NULL,
                item_name TEXT NOT NULL,
                quantity INTEGER NOT NULL,
                unit_price REAL NOT NULL,
                total REAL NOT NULL,
                status TEXT NOT NULL DEFAULT 'PENDING',
                created_at TEXT NOT NULL,
                FOREIGN KEY(item_id) REFERENCES items(id)
            )
        """)


def money(amount: float) -> str:
    return f"₱{amount:,.2f}"


def is_admin(interaction: discord.Interaction) -> bool:
    return interaction.user.guild_permissions.manage_guild or interaction.user.guild_permissions.administrator


async def admin_only(interaction: discord.Interaction) -> bool:
    if not is_admin(interaction):
        await interaction.response.send_message(
            "You need **Manage Server** permission to use this command.",
            ephemeral=True
        )
        return False
    return True


@bot.event
async def on_ready():
    setup_database()
    try:
        if GUILD_ID:
            guild = discord.Object(id=int(GUILD_ID))
            bot.tree.copy_global_to(guild=guild)
            synced = await bot.tree.sync(guild=guild)
            print(f"Logged in as {bot.user}. Synced {len(synced)} commands to guild {GUILD_ID}.")
        else:
            synced = await bot.tree.sync()
            print(f"Logged in as {bot.user}. Synced {len(synced)} global commands.")
    except Exception as exc:
        print(f"Command sync failed: {exc}")


@bot.tree.command(name="shop", description="Browse the available game items.")
async def shop(interaction: discord.Interaction):
    with db() as conn:
        rows = conn.execute(
            "SELECT name, description, price, stock FROM items WHERE active = 1 ORDER BY name"
        ).fetchall()

    if not rows:
        await interaction.response.send_message(
            "The shop is currently empty. Please check back later.",
            ephemeral=True
        )
        return

    embed = discord.Embed(
        title="🎮 Game Item Shop",
        description="Browse our available items. Use `/buy` to place an order.",
        color=discord.Color.blurple()
    )
    for item in rows[:25]:
        availability = f"{item['stock']} in stock" if item["stock"] > 0 else "Out of stock"
        embed.add_field(
            name=f"{item['name']} · {money(item['price'])}",
            value=f"{item['description']}\n**Availability:** {availability}",
            inline=False
        )
    embed.set_footer(text="Orders are subject to stock availability. Payments are arranged with staff.")
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="buy", description="Place an order for a game item.")
@app_commands.describe(item="Exact item name as shown in /shop", quantity="How many you want to order")
@app_commands.checks.cooldown(2, 15.0)
async def buy(interaction: discord.Interaction, item: str, quantity: app_commands.Range[int, 1, 50]):
    await interaction.response.defer(ephemeral=True)

    with db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        product = conn.execute(
            "SELECT * FROM items WHERE name = ? COLLATE NOCASE AND active = 1",
            (item.strip(),)
        ).fetchone()

        if product is None:
            await interaction.followup.send("I couldn't find that item. Check `/shop` for the exact name.")
            return
        if product["stock"] < quantity:
            await interaction.followup.send(
                f"Not enough stock. **{product['name']}** has {product['stock']} available."
            )
            return

        total = product["price"] * quantity
        conn.execute("UPDATE items SET stock = stock - ? WHERE id = ?", (quantity, product["id"]))
        cursor = conn.execute(
            """INSERT INTO orders
               (user_id, item_id, item_name, quantity, unit_price, total, status, created_at)
               VALUES (?, ?, ?, ?, ?, ?, 'PENDING', ?)""",
            (
                interaction.user.id, product["id"], product["name"], quantity,
                product["price"], total, datetime.now(timezone.utc).isoformat()
            )
        )
        order_id = cursor.lastrowid

    await interaction.followup.send(
        f"✅ Order **#{order_id}** created!\n"
        f"**Item:** {product['name']}\n"
        f"**Quantity:** {quantity}\n"
        f"**Total:** {money(total)}\n"
        f"**Status:** PENDING\n\n"
        "A staff member will contact you with payment and delivery instructions. "
        "Do not share your game password or login codes."
    )


@bot.tree.command(name="myorders", description="View your recent shop orders.")
async def myorders(interaction: discord.Interaction):
    with db() as conn:
        rows = conn.execute(
            """SELECT id, item_name, quantity, total, status, created_at
               FROM orders WHERE user_id = ? ORDER BY id DESC LIMIT 10""",
            (interaction.user.id,)
        ).fetchall()

    if not rows:
        await interaction.response.send_message("You don't have any orders yet.", ephemeral=True)
        return

    embed = discord.Embed(title="📦 Your Orders", color=discord.Color.blurple())
    for order in rows:
        embed.add_field(
            name=f"Order #{order['id']} · {order['status']}",
            value=f"{order['quantity']} × {order['item_name']} | **{money(order['total'])}**",
            inline=False
        )
    await interaction.response.send_message(embed=embed, ephemeral=True)


@bot.tree.command(name="additem", description="Add a new game item to the shop (admin only).")
@app_commands.describe(name="Item name", description="Short item description", price="Price in PHP", stock="Starting stock")
async def additem(
    interaction: discord.Interaction,
    name: app_commands.Range[str, 2, 80],
    description: app_commands.Range[str, 2, 250],
    price: app_commands.Range[float, 0.01, 1000000],
    stock: app_commands.Range[int, 0, 100000]
):
    if not await admin_only(interaction):
        return
    try:
        with db() as conn:
            conn.execute(
                "INSERT INTO items (name, description, price, stock) VALUES (?, ?, ?, ?)",
                (name.strip(), description.strip(), float(price), int(stock))
            )
        await interaction.response.send_message(
            f"✅ Added **{name}** to the shop at **{money(float(price))}** with **{stock}** in stock.",
            ephemeral=True
        )
    except sqlite3.IntegrityError:
        await interaction.response.send_message(
            "An item with that name already exists. Use `/restock` to add more stock.",
            ephemeral=True
        )


@bot.tree.command(name="restock", description="Add stock to an existing item (admin only).")
async def restock(
    interaction: discord.Interaction,
    item: str,
    quantity: app_commands.Range[int, 1, 100000]
):
    if not await admin_only(interaction):
        return
    with db() as conn:
        cursor = conn.execute(
            "UPDATE items SET stock = stock + ? WHERE name = ? COLLATE NOCASE AND active = 1",
            (quantity, item.strip())
        )
        if cursor.rowcount == 0:
            await interaction.response.send_message("Item not found. Check the name in `/shop`.", ephemeral=True)
            return
        row = conn.execute("SELECT stock FROM items WHERE name = ? COLLATE NOCASE", (item.strip(),)).fetchone()
    await interaction.response.send_message(
        f"✅ Restocked **{item}**. New stock: **{row['stock']}**.",
        ephemeral=True
    )


@bot.tree.command(name="orders", description="View pending orders (admin only).")
async def orders(interaction: discord.Interaction):
    if not await admin_only(interaction):
        return
    with db() as conn:
        rows = conn.execute(
            "SELECT id, user_id, item_name, quantity, total, created_at FROM orders WHERE status = 'PENDING' ORDER BY id ASC LIMIT 20"
        ).fetchall()

    if not rows:
        await interaction.response.send_message("There are no pending orders.", ephemeral=True)
        return

    embed = discord.Embed(title="🧾 Pending Orders", color=discord.Color.orange())
    for order in rows:
        embed.add_field(
            name=f"Order #{order['id']} · {money(order['total'])}",
            value=f"Customer: <@{order['user_id']}>\n{order['quantity']} × {order['item_name']}",
            inline=False
        )
    await interaction.response.send_message(embed=embed, ephemeral=True)


@bot.tree.command(name="complete", description="Mark an order as completed (admin only).")
async def complete(interaction: discord.Interaction, order_id: app_commands.Range[int, 1, 2147483647]):
    if not await admin_only(interaction):
        return
    with db() as conn:
        cursor = conn.execute(
            "UPDATE orders SET status = 'COMPLETED' WHERE id = ? AND status = 'PENDING'",
            (order_id,)
        )
    if cursor.rowcount == 0:
        await interaction.response.send_message(
            "Pending order not found. It may already be completed or cancelled.",
            ephemeral=True
        )
        return
    await interaction.response.send_message(f"✅ Order **#{order_id}** marked as completed.", ephemeral=True)


@bot.tree.command(name="cancel", description="Cancel an order and return its stock (admin only).")
async def cancel(interaction: discord.Interaction, order_id: app_commands.Range[int, 1, 2147483647]):
    if not await admin_only(interaction):
        return
    with db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        order = conn.execute(
            "SELECT * FROM orders WHERE id = ? AND status = 'PENDING'",
            (order_id,)
        ).fetchone()
        if order is None:
            await interaction.response.send_message(
                "Pending order not found. It may already be completed or cancelled.",
                ephemeral=True
            )
            return
        conn.execute("UPDATE orders SET status = 'CANCELLED' WHERE id = ?", (order_id,))
        conn.execute("UPDATE items SET stock = stock + ? WHERE id = ?", (order["quantity"], order["item_id"]))
    await interaction.response.send_message(
        f"↩️ Order **#{order_id}** cancelled and **{order['quantity']}** unit(s) returned to stock.",
        ephemeral=True
    )


@bot.tree.error
async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    if isinstance(error, app_commands.CommandOnCooldown):
        message = f"Please wait {error.retry_after:.1f} seconds before using `/buy` again."
    else:
        print(f"Command error: {error}")
        message = "Something went wrong. Please try again or contact a server admin."

    if interaction.response.is_done():
        await interaction.followup.send(message, ephemeral=True)
    else:
        await interaction.response.send_message(message, ephemeral=True)


if not TOKEN:
    raise RuntimeError("Missing DISCORD_BOT_TOKEN. Add it to your .env file.")

setup_database()
bot.run(TOKEN)
