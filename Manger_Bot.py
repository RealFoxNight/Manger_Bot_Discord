import discord
from discord.ext import commands
from discord import app_commands
import aiosqlite
import re
from datetime import timedelta

TOKEN = "YOUR_BOT_TOKEN"
DB_NAME = "bot.db"

intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(command_prefix="!", intents=intents)

# ---------- DATABASE ----------
async def init_db():
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("""
        CREATE TABLE IF NOT EXISTS guilds (
            guild_id INTEGER PRIMARY KEY,
            anti_link INTEGER DEFAULT 0,
            log_channel INTEGER
        )
        """)
        await db.commit()

async def get_log_channel(guild_id):
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute(
            "SELECT log_channel FROM guilds WHERE guild_id = ?",
            (guild_id,)
        ) as cur:
            row = await cur.fetchone()
            return row[0] if row else None

async def send_log(guild, embed):
    channel_id = await get_log_channel(guild.id)
    if channel_id:
        channel = guild.get_channel(channel_id)
        if channel:
            await channel.send(embed=embed)

# ---------- READY ----------
@bot.event
async def on_ready():
    await init_db()
    await bot.tree.sync()
    print(f"✅ Logged in as {bot.user}")

# ---------- UTIL ----------
def is_link(text):
    return re.search(r"https?://|discord\.gg/", text)

async def anti_link_enabled(guild_id):
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute(
            "SELECT anti_link FROM guilds WHERE guild_id = ?",
            (guild_id,)
        ) as cur:
            row = await cur.fetchone()
            return row and row[0] == 1

def log_embed(title, description):
    return discord.Embed(
        title=title,
        description=description,
        color=discord.Color.red()
    )

# ---------- AUTOMOD ----------
@bot.event
async def on_message(message):
    if message.author.bot or not message.guild:
        return

    if await anti_link_enabled(message.guild.id):
        if is_link(message.content):
            await message.delete()
            await message.channel.send(
                f"🚫 {message.author.mention} لینک مجاز نیست",
                delete_after=3
            )

            embed = log_embed(
                "🚫 Anti-Link",
                f"User: {message.author}\nChannel: {message.channel.mention}\nContent: {message.content}"
            )
            await send_log(message.guild, embed)

    await bot.process_commands(message)

# ---------- MODERATION ----------
class Moderation(app_commands.Group):
    def __init__(self):
        super().__init__(name="mod", description="Moderation commands")

    @app_commands.command(description="Ban a member")
    @app_commands.checks.has_permissions(ban_members=True)
    async def ban(self, interaction, member: discord.Member, reason: str = "No reason"):
        if member.top_role >= interaction.user.top_role:
            return await interaction.response.send_message("❌ مجاز نیست", ephemeral=True)

        await member.ban(reason=reason)
        await interaction.response.send_message(f"🔨 {member} بن شد")

        embed = log_embed(
            "🔨 Ban",
            f"User: {member}\nBy: {interaction.user}\nReason: {reason}"
        )
        await send_log(interaction.guild, embed)

    @app_commands.command(description="Kick a member")
    @app_commands.checks.has_permissions(kick_members=True)
    async def kick(self, interaction, member: discord.Member, reason: str = "No reason"):
        await member.kick(reason=reason)
        await interaction.response.send_message(f"👢 {member} کیک شد")

        embed = log_embed(
            "👢 Kick",
            f"User: {member}\nBy: {interaction.user}\nReason: {reason}"
        )
        await send_log(interaction.guild, embed)

    @app_commands.command(description="Timeout a member")
    @app_commands.checks.has_permissions(moderate_members=True)
    async def timeout(self, interaction, member: discord.Member, minutes: int):
        await member.timeout(discord.utils.utcnow() + timedelta(minutes=minutes))
        await interaction.response.send_message(f"⏳ {member} تایم‌اوت شد")

        embed = log_embed(
            "⏳ Timeout",
            f"User: {member}\nBy: {interaction.user}\nDuration: {minutes} minutes"
        )
        await send_log(interaction.guild, embed)

    @app_commands.command(description="Clear messages")
    @app_commands.checks.has_permissions(manage_messages=True)
    async def clear(self, interaction, amount: int):
        await interaction.channel.purge(limit=amount)
        await interaction.response.send_message("🧹 پیام‌ها پاک شد", ephemeral=True)

        embed = log_embed(
            "🧹 Clear",
            f"Channel: {interaction.channel.mention}\nBy: {interaction.user}\nAmount: {amount}"
        )
        await send_log(interaction.guild, embed)

bot.tree.add_command(Moderation())

# ---------- SETTINGS ----------
@bot.tree.command(description="ساخت و تنظیم چنل لاگ")
@app_commands.checks.has_permissions(administrator=True)
async def setlog(interaction):
    guild = interaction.guild

    channel = await guild.create_text_channel(
        name="bot-logs",
        reason="Bot log channel"
    )

    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "INSERT OR REPLACE INTO guilds (guild_id, log_channel) VALUES (?, ?)",
            (guild.id, channel.id)
        )
        await db.commit()

    await interaction.response.send_message(
        f"📜 چنل لاگ ساخته شد: {channel.mention}"
    )

@bot.tree.command(description="فعال/غیرفعال کردن Anti-Link")
@app_commands.checks.has_permissions(administrator=True)
async def antilink(interaction, status: bool):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "INSERT OR REPLACE INTO guilds (guild_id, anti_link) VALUES (?, ?)",
            (interaction.guild.id, int(status))
        )
        await db.commit()

    await interaction.response.send_message(
        f"🔗 Anti-Link {'فعال شد' if status else 'غیرفعال شد'}"
    )

# ---------- ERROR ----------
@bot.tree.error
async def on_app_command_error(interaction, error):
    if isinstance(error, app_commands.MissingPermissions):
        await interaction.response.send_message("❌ دسترسی نداری", ephemeral=True)
    else:
        await interaction.response.send_message("⚠️ خطای ناشناخته", ephemeral=True)
        raise error

# ---------- RUN ----------
bot.run(TOKEN)
