import base64
import logging
import re
import secrets

log = logging.getLogger("red.gsus-cogs.nextcloud.provisioner")

# Maps Discord role IDs to Nextcloud group names.
ROLE_TO_GROUP: dict[str, str] = {
    "1093378118376493066": "Tech",  # Techteam role
}

# Every provisioned account is placed in this group regardless of roles.
BASE_GROUP = "GSUS (everyone)"


class UserAlreadyExistsError(Exception):
    """Raised when the Nextcloud account already exists."""


class ProvisioningError(Exception):
    """Raised when the Nextcloud OCS API returns an unexpected error."""


class InvalidUsernameError(ProvisioningError):
    """Raised when the Discord username cannot be normalized safely."""


def _generate_password() -> str:
    """Return a 16-byte cryptographically random URL-safe base64 password."""
    return base64.urlsafe_b64encode(secrets.token_bytes(16)).rstrip(b"=").decode()


def normalize_username(username: str) -> str:
    """Normalize Discord name into a safe Nextcloud username.

    This function only allows characters permitted by Nextcloud usernames.
    If the input cannot be safely normalized, it raises ``ValueError``.
    """
    username = username.strip()
    username = re.sub(r"[^A-Za-z0-9._-]+", "_", username)
    username = username.strip("._-")

    if not username:
        raise InvalidUsernameError(
            "Discord username cannot be normalized into a valid Nextcloud username."
        )

    if len(username) > 64:
        username = username[:64].rstrip("._-")
        if not username:
            raise InvalidUsernameError(
                "Discord username cannot be normalized into a valid Nextcloud username."
            )

    return username


def _roles_to_groups(role_ids: list[str]) -> list[str]:
    """Convert a list of Discord role ID strings to Nextcloud group names."""
    groups = [ROLE_TO_GROUP[r] for r in role_ids if r in ROLE_TO_GROUP]
    groups.append(BASE_GROUP)
    log.debug("Mapped roles %s -> groups %s", role_ids, groups)
    return groups


async def provision_account(
    api: "NextCloudAPI", username: str, role_ids: list[str]
) -> dict[str, str]:
    """
    Provision a new (disabled) Nextcloud account for *username*.

    Parameters
    ----------
    api:
        An initialised :class:`NextCloudAPI` instance.
    username:
        The Discord username, used as the Nextcloud username.
    role_ids:
        The Discord role IDs held by the user, used to determine group membership.

    Returns
    -------
    dict with ``username`` and ``password`` keys.

    Raises
    ------
    UserAlreadyExistsError
        If the account already exists in Nextcloud.
    ProvisioningError
        If the OCS API rejects the creation request.
    """
    if await api.user_exists(username):
        raise UserAlreadyExistsError(username)

    password = _generate_password()
    groups = _roles_to_groups(role_ids)

    log.info("Provisioning Nextcloud account for '%s' in groups %s", username, groups)
    await api.create_ocs_user(username, password, groups)
    await api.disable_ocs_user(username)

    return {"username": username, "password": password}
