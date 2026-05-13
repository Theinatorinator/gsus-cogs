from io import BytesIO
from typing import Optional

import discord
from discord import Forbidden
from redbot.core import commands
from redbot.core.utils.chat_formatting import inline

from nextcloud.nextcloud_api import NextCloudAPI
from nextcloud.provisioner import (
    InvalidUsernameError,
    UserAlreadyExistsError,
    ProvisioningError,
    normalize_username,
    provision_account,
)
from tsutils.cogs.apicog import CogWithEndpoints, endpoint


class NextCloud(CogWithEndpoints):
    """A cog to interface with NextCloud."""

    GSUS_SERVER_ID = 1054471846436798535

    def __init__(self, bot, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.bot = bot
        self.api: NextCloudAPI | None = None

    async def cog_load(self):
        await super().cog_load()

        keys = await self.bot.get_shared_api_tokens("nextcloud")
        if "nextcloud_secret" not in keys:
            raise ValueError(
                "NextCloud cog requires 'nextcloud_secret' shared_api_token. "
                "Set this via [p]set api nextcloud nextcloud_secret <token>"
            )

        base_url = keys.get("nextcloud_base_url", "https://admin.gsus.work")
        self.api = NextCloudAPI(keys["nextcloud_secret"], base_url=base_url)

    async def red_get_data_for_user(self, *, user_id):
        """Get a user's personal data."""
        data = "No data is stored for user with ID {}.\n".format(user_id)
        return {"user_data.txt": BytesIO(data.encode())}

    async def red_delete_data_for_user(self, *, requester, user_id):
        """Delete a user's personal data.

        No personal data is stored in this cog.
        """
        return

    # ------------------------------------------------------------------
    # API endpoint - Get user info
    # ------------------------------------------------------------------

    @endpoint("user_info")
    async def user_info(self, user_id: int):
        """Get info about a Discord user for use by Nextcloud."""
        guild = self.bot.get_guild(self.GSUS_SERVER_ID)
        if guild is None:
            return {
                "response": {"error": "GSUS server is unavailable."},
                "status": 503,
            }

        try:
            member = await guild.fetch_member(user_id)
        except discord.NotFound:
            return {
                "response": {"error": "Member not in GSUS server."},
                "status": 404,
            }

        return {
            "response": {
                "avatar_url": member.avatar.url if member.avatar else None,
                "name": member.name,
                "account_creation": str(member.created_at.timestamp()),
                "roles": [str(role.id) for role in member.roles],
            },
            "status": 200,
        }

    # ------------------------------------------------------------------
    # Commands
    # ------------------------------------------------------------------

    @commands.group()
    async def nextcloud(self, ctx):
        """Interface with NextCloud."""
        ...

    @nextcloud.group()
    async def account(self, ctx):
        """Deal with your account."""
        ...

    @account.command()
    async def new(self, ctx, user: Optional[discord.Member]):
        """Create a new NextCloud account.

        Optionally pass a server member to create an account on their behalf
        (admin use). Defaults to the command invoker.
        """
        member = await self._resolve_member(ctx, user)
        if member is None:
            return

        role_ids = self._member_role_ids(member)
        try:
            username = normalize_username(member.name)
            result = await self._provision_account(username, role_ids)
        except InvalidUsernameError:
            await ctx.send(
                "Unable to convert the Discord username into a valid Nextcloud username. "
                "Please contact a member of the Tech Team."
            )
            return
        except UserAlreadyExistsError:
            await ctx.send("You already have an account.")
            return
        except ProvisioningError:
            await ctx.send(
                "The account could not be created. Please contact a member of the Tech Team."
            )
            raise
        except Exception:
            await ctx.send(
                "The bot has died :( Please contact a member of the Tech Team."
            )
            raise

        await ctx.tick()
        await self._send_credentials(ctx, member, result)

    async def _resolve_member(
        self, ctx, user: Optional[discord.Member]
    ) -> Optional[discord.Member]:
        """Resolve the target Discord member for account creation."""
        if user is not None:
            return user

        if isinstance(ctx.author, discord.Member):
            return ctx.author

        guild = self.bot.get_guild(self.GSUS_SERVER_ID)
        if guild is None:
            await ctx.send("GSUS server is unavailable. Please try again later.")
            return None

        try:
            return await guild.fetch_member(ctx.author.id)
        except discord.NotFound:
            await ctx.send("You don't appear to be a member of the GSUS server.")
            return None

    def _member_role_ids(self, member: discord.Member) -> list[str]:
        """Return the member's role IDs as a list of strings."""
        return [str(role.id) for role in member.roles]

    async def _provision_account(
        self, username: str, role_ids: list[str]
    ) -> dict[str, str]:
        """Provision the NextCloud account and return the generated credentials."""
        if self.api is None:
            raise ProvisioningError("NextCloud API is not configured.")

        return await provision_account(self.api, username, role_ids)

    async def _send_response(self, ctx, content: str, *, hidden: bool = False) -> None:
        """Send a response in the invoking context, using ephemeral mode when available."""
        if hidden and getattr(ctx, "interaction", None) is not None:
            try:
                await ctx.send(content, hidden=True)
                return
            except TypeError:
                pass

        await ctx.send(content)

    async def _send_credentials(
        self, ctx, member: discord.Member, result: dict[str, str]
    ) -> None:
        """DM the new account credentials to the member.

        If the bot cannot DM the target, notify the invoking context.
        """
        message = (
            "Your NextCloud account has been created.\n\n"
            f"Username: {inline(result['username'])}\n"
            f"Password: {inline(result['password'])}"
        )

        try:
            await member.send(message)
        except Forbidden:
            await self._send_response(
                ctx,
                "Account created, but I could not DM the user."
                "Please contact a member of the Tech Team.",
                hidden=True,
            )
