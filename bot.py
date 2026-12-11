import os
import asyncio
import discord
from discord.ext import commands
from discord import app_commands

# ==============================================================================
# إعدادات بوت Crystal Gate (التوكن مُجهز بالفعل)
# ==============================================================================
TOKEN =os.getenv("DISCORD_TOKEN")

# (اختياري) ضع آي دي رتبة الإدارة التي تشرف على التذاكر (أو اتركه 0 للمسؤولين فقط)
STAFF_ROLE_ID = 0

# (اختياري) ضع آي دي الكاتيجوري (Category) التي تُنشأ بداخلها رومات التذاكر
# إذا تركته 0، ستُنشأ التذكرة في نفس قسم الروم الحالي
TICKET_CATEGORY_ID = 0

# (اختياري) ضع آي دي رتبة الإدارة التي تُمنح تلقائياً عند قبول المتقدم (0 = بدون منح تلقائي)
ADMIN_ROLE_ID = 0

# (اختياري) ضع آي دي روم اللوق (Log) لتسجيل إغلاق التذاكر والطلبات (0 = بدون لوق)
LOG_CHANNEL_ID = 0
# ==============================================================================

TICKET_SECTIONS = {
    "support": ("دعم فني وإدارة", "تذكرة دعم فني أو تواصل مع الإدارة", discord.Color.blue()),
    "shop": ("طلب من المتجر", "تذكرة طلب وشراء من المتجر", discord.Color.purple()),
    "report": ("شكوى على لاعب أو إداري", "تذكرة تقديم شكوى أو بلاغ", discord.Color.orange()),
}


async def send_log(guild: discord.Guild, embed: discord.Embed):
    if LOG_CHANNEL_ID:
        ch = guild.get_channel(LOG_CHANNEL_ID)
        if ch:
            try:
                await ch.send(embed=embed)
            except discord.Forbidden:
                pass


# ==============================================================================
# 1. نظام التذاكر (التحكم داخل روم التذكرة)
# ==============================================================================
class TicketControlView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    def _is_staff(self, member: discord.Member) -> bool:
        if member.guild_permissions.administrator:
            return True
        if STAFF_ROLE_ID and any(r.id == STAFF_ROLE_ID for r in member.roles):
            return True
        return False

    @discord.ui.button(
        label="استلام التذكرة",
        style=discord.ButtonStyle.success,
        custom_id="ticket_ctrl:claim",
    )
    async def claim_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self._is_staff(interaction.user):
            await interaction.response.send_message("هذا الزر مخصص للإدارة فقط.", ephemeral=True)
            return

        button.disabled = True
        button.label = f"مستلمة: {interaction.user.display_name}"
        await interaction.response.edit_message(view=self)
        await interaction.channel.send(f"تم استلام التذكرة من قبل الإداري {interaction.user.mention}.")

    @discord.ui.button(
        label="إغلاق التذكرة",
        style=discord.ButtonStyle.danger,
        custom_id="ticket_ctrl:close",
    )
    async def close_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message("سيتم إغلاق التذكرة وحذف الروم خلال 3 ثوانٍ...")

        log_embed = discord.Embed(
            title="إغلاق تذكرة",
            description=f"**الروم:** `{interaction.channel.name}`\n**أُغلقت بواسطة:** {interaction.user.mention}",
            color=discord.Color.red(),
        )
        await send_log(interaction.guild, log_embed)

        await asyncio.sleep(3)
        try:
            await interaction.channel.delete(reason=f"إغلاق التذكرة بواسطة {interaction.user}")
        except discord.Forbidden:
            await interaction.followup.send("لا أملك صلاحية حذف الروم!", ephemeral=True)


# ==============================================================================
# 2. نظام التقديم الإداري (يصل على الخاص لصاحب السيرفر)
# ==============================================================================
class ApplyModal(discord.ui.Modal, title="استمارة التقديم للإدارة"):
    name_age = discord.ui.TextInput(
        label="الاسم والعمر",
        placeholder="مثال: حمودي - 20 سنة",
        required=True,
        max_length=100,
    )
    experience = discord.ui.TextInput(
        label="الخبرة السابقة في الإدارة",
        placeholder="اذكر السيرفرات أو المهام التي أشرفت عليها...",
        style=discord.TextStyle.paragraph,
        required=True,
        max_length=500,
    )
    reason_hours = discord.ui.TextInput(
        label="سبب التقديم وعدد ساعات التفرغ يومياً",
        placeholder="اكتب سبب رغبتك وعدد ساعات تواجدك...",
        style=discord.TextStyle.paragraph,
        required=True,
        max_length=500,
    )

    async def on_submit(self, interaction: discord.Interaction):
        embed = discord.Embed(
            title="طلب تقديم إداري جديد",
            color=discord.Color.gold(),
        )
        embed.set_author(
            name=f"{interaction.user.display_name} (@{interaction.user.name})",
            icon_url=interaction.user.display_avatar.url,
        )
        embed.add_field(name="المتقدم", value=interaction.user.mention, inline=True)
        embed.add_field(name="السيرفر", value=interaction.guild.name, inline=True)
        embed.add_field(name="الاسم والعمر", value=self.name_age.value, inline=False)
        embed.add_field(name="الخبرة السابقة", value=self.experience.value, inline=False)
        embed.add_field(name="سبب التقديم والتفرغ", value=self.reason_hours.value, inline=False)
        embed.set_footer(text=f"{interaction.user.id}|{interaction.guild.id}")

        try:
            owner = await bot.fetch_user(interaction.guild.owner_id)
            await owner.send(embed=embed, view=ReviewView())
            await interaction.response.send_message(
                "تم إرسال طلبك بنجاح إلى صاحب السيرفر على الخاص!",
                ephemeral=True,
            )
        except discord.Forbidden:
            await interaction.response.send_message(
                "تعذر إرسال الطلب؛ يرجى التأكد من أن الخاص لدى صاحب السيرفر مفتوح.",
                ephemeral=True,
            )


class ReviewView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    async def _handle_decision(self, interaction: discord.Interaction, accepted: bool):
        embed = interaction.message.embeds[0]
        footer_parts = (embed.footer.text or "").split("|")
        applicant_id = int(footer_parts[0]) if len(footer_parts) >= 1 and footer_parts[0].isdigit() else None
        guild_id = int(footer_parts[1]) if len(footer_parts) >= 2 and footer_parts[1].isdigit() else None

        if accepted:
            embed.color = discord.Color.green()
            embed.add_field(name="حالة الطلب", value="مقبول", inline=False)
            dm_msg = "مبارك! تم قبول طلبك للانضمام إلى الإدارة."
            if ADMIN_ROLE_ID and applicant_id and guild_id:
                guild = bot.get_guild(guild_id)
                if guild:
                    member = guild.get_member(applicant_id)
                    role = guild.get_role(ADMIN_ROLE_ID)
                    if member and role:
                        try:
                            await member.add_roles(role, reason="قبول التقديم الإداري")
                        except discord.Forbidden:
                            pass
        else:
            embed.color = discord.Color.red()
            embed.add_field(name="حالة الطلب", value="مرفوض", inline=False)
            dm_msg = "نعتذر، تم رفض طلبك للانضمام إلى الإدارة في الوقت الحالي."

        for item in self.children:
            item.disabled = True

        await interaction.response.edit_message(embed=embed, view=self)

        if applicant_id:
            try:
                applicant = await bot.fetch_user(applicant_id)
                await applicant.send(dm_msg)
            except discord.Forbidden:
                pass

    @discord.ui.button(label="قبول", style=discord.ButtonStyle.success, custom_id="dm_review:accept")
    async def accept_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._handle_decision(interaction, accepted=True)

    @discord.ui.button(label="رفض", style=discord.ButtonStyle.danger, custom_id="dm_review:reject")
    async def reject_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._handle_decision(interaction, accepted=False)


# ==============================================================================
# 3. اللوحة الرئيسية (قائمة أقسام التكت + زر التقديم الإداري بالأسفل)
# ==============================================================================
class MainPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.select(
        placeholder="اختر قسم التذكرة لفتح تكت...",
        custom_id="main_panel:ticket_select",
        row=0,
        options=[
            discord.SelectOption(
                label="دعم فني وإدارة",
                value="support",
                description="للاستفسارات أو التواصل مع الإدارة",
            ),
            discord.SelectOption(
                label="طلب من المتجر",
                value="shop",
                description="للطلبات والمشتريات من المتجر",
            ),
            discord.SelectOption(
                label="شكوى على لاعب أو إداري",
                value="report",
                description="لتقديم بلاغ أو شكوى بسرية تامة",
            ),
        ],
    )
    async def ticket_select(self, interaction: discord.Interaction, select: discord.ui.Select):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        section_key = select.values[0]
        section_name, section_desc, section_color = TICKET_SECTIONS[section_key]

        existing = discord.utils.find(
            lambda ch: ch.topic == f"ticket_owner:{interaction.user.id}",
            guild.text_channels,
        )
        if existing:
            await interaction.followup.send(
                f"لديك تذكرة مفتوحة بالفعل: {existing.mention}",
                ephemeral=True,
            )
            return

        category = guild.get_channel(TICKET_CATEGORY_ID) if TICKET_CATEGORY_ID else interaction.channel.category

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(
                view_channel=True, send_messages=True, read_message_history=True, attach_files=True
            ),
            guild.me: discord.PermissionOverwrite(
                view_channel=True, send_messages=True, manage_channels=True, read_message_history=True
            ),
        }
        if STAFF_ROLE_ID:
            staff_role = guild.get_role(STAFF_ROLE_ID)
            if staff_role:
                overwrites[staff_role] = discord.PermissionOverwrite(
                    view_channel=True, send_messages=True, read_message_history=True
                )

        safe_name = "".join(c for c in interaction.user.name.lower() if c.isalnum())[:12] or "user"
        channel_name = f"ticket-{section_key}-{safe_name}"

        ticket_channel = await guild.create_text_channel(
            name=channel_name,
            category=category,
            overwrites=overwrites,
            topic=f"ticket_owner:{interaction.user.id}",
            reason=f"تذكرة جديدة ({section_name}) بواسطة {interaction.user}",
        )

        welcome_embed = discord.Embed(
            title=f"تذكرة: {section_name}",
            description=(
                f"أهلاً بك {interaction.user.mention}!\n"
                f"**القسم:** {section_desc}\n\n"
                "يرجى كتابة تفاصيل طلبك أو مشكلتك هنا وسيتم الرد عليك من قبل الإدارة قريباً."
            ),
            color=section_color,
        )
        staff_ping = f"<@&{STAFF_ROLE_ID}>" if STAFF_ROLE_ID else ""
        await ticket_channel.send(
            content=f"{interaction.user.mention} {staff_ping}".strip(),
            embed=welcome_embed,
            view=TicketControlView(),
        )
        await interaction.followup.send(
            f"تم فتح تذكرتك بنجاح: {ticket_channel.mention}",
            ephemeral=True,
        )

    @discord.ui.button(
        label="تقديم للإدارة",
        style=discord.ButtonStyle.primary,
        custom_id="main_panel:admin_apply",
        row=1,
    )
    async def admin_apply_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(ApplyModal())


# ==============================================================================
# 4. تشغيل البوت والأوامر
# ==============================================================================
class CrystalGateBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        intents.members = True
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self):
        self.add_view(MainPanelView())
        self.add_view(TicketControlView())
        self.add_view(ReviewView())
        await self.tree.sync()


bot = CrystalGateBot()


@bot.event
async def on_ready():
    print(f"Ready: {bot.user} (ID: {bot.user.id})")


def build_panel_embed(guild: discord.Guild) -> discord.Embed:
    return discord.Embed(
        title=f"مركز الدعم والتقديم — {guild.name}",
        description=(
            "**لفتح تذكرة:** اختر القسم المناسب من القائمة بالأسفل:\n"
            "- **دعم فني وإدارة:** للاستفسارات والمساعدة العامة.\n"
            "- **طلب من المتجر:** للطلبات والمشتريات.\n"
            "- **شكوى على لاعب أو إداري:** لتقديم بلاغ بسرية.\n\n"
            "**للتقديم على الإدارة:** اضغط زر **تقديم للإدارة** بالأسفل لإرسال استمارتك لصاحب السيرفر."
        ),
        color=discord.Color.blurple(),
    )


@bot.command(name="setup")
@commands.has_permissions(administrator=True)
async def setup_prefix(ctx: commands.Context):
    await ctx.send(embed=build_panel_embed(ctx.guild), view=MainPanelView())


@bot.tree.command(name="setup", description="نشر لوحة التذاكر والتقديم الإداري")
@app_commands.checks.has_permissions(administrator=True)
async def setup_slash(interaction: discord.Interaction):
    await interaction.response.send_message(
        embed=build_panel_embed(interaction.guild),
        view=MainPanelView(),
    )


if __name__ == "__main__":
    bot.run(TOKEN)
