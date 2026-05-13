import base64
import logging
import xml.etree.ElementTree as ET
from typing import Any
from urllib.parse import quote

import aiohttp

from .provisioner import ProvisioningError

log = logging.getLogger("red.gsus-cogs.nextcloud.api")


class NextCloudAPI:
    """A small Nextcloud OCS provisioning client."""

    BASE_URL = "https://admin.gsus.work/{endpoint}"

    def __init__(
        self, nextcloud_secret: str, base_url: str | None = None, timeout: float = 10.0
    ):
        self.nextcloud_secret = nextcloud_secret.strip()
        self.base_url = base_url or self.BASE_URL
        self.timeout = aiohttp.ClientTimeout(total=timeout)

    def _auth_header(self) -> str:
        """Return the Authorization header value."""
        secret = self.nextcloud_secret
        if secret.startswith("Basic "):
            return secret
        if ":" in secret and " " not in secret:
            encoded = base64.b64encode(secret.encode()).decode()
            return f"Basic {encoded}"
        return f"Basic {secret}"

    def get_headers(self, *, ocs: bool = False) -> dict[str, str]:
        """Build headers for a normal or OCS request."""
        headers = {"Authorization": self._auth_header()}
        if ocs:
            headers["OCS-APIRequest"] = "true"
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        return headers

    def _url(self, endpoint: str) -> str:
        """Build the full URL for an endpoint."""
        endpoint = endpoint.lstrip("/")
        endpoint = quote(endpoint, safe="/")
        return self.base_url.format(endpoint=endpoint)

    async def get(
        self, endpoint: str, qps: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Send a GET request and return JSON."""
        url = self._url(endpoint)
        headers = self.get_headers()

        async with aiohttp.ClientSession(timeout=self.timeout) as session:
            async with session.get(url, headers=headers, params=qps or {}) as resp:
                resp.raise_for_status()
                return await resp.json()

    async def post(
        self,
        endpoint: str,
        data: dict[str, Any],
        extra_headers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """Send a POST request and return JSON."""
        url = self._url(endpoint)
        headers = self.get_headers() | (extra_headers or {})

        async with aiohttp.ClientSession(timeout=self.timeout) as session:
            async with session.post(url, headers=headers, data=data) as resp:
                resp.raise_for_status()
                return await resp.json()

    def _parse_ocs_status(self, text: str) -> int | None:
        """Parse the OCS XML status code from a response."""
        try:
            root = ET.fromstring(text)
        except ET.ParseError:
            return None

        statuscode = root.findtext("./meta/statuscode")
        if statuscode is None:
            return None
        try:
            return int(statuscode)
        except ValueError:
            return None

    async def user_exists(self, username: str) -> bool:
        """Return True when the named Nextcloud user exists."""
        url = self._url(f"ocs/v1.php/cloud/users/{username}")

        async with aiohttp.ClientSession(timeout=self.timeout) as session:
            async with session.get(url, headers=self.get_headers(ocs=True)) as resp:
                if resp.status == 404:
                    log.debug("user_exists(%s) status=404", username)
                    return False

                text = await resp.text()
                log.debug(
                    "user_exists(%s) status=%s body=%s",
                    username,
                    resp.status,
                    text[:200],
                )

                statuscode = self._parse_ocs_status(text)
                if statuscode == 100:
                    return True
                if statuscode == 404:
                    return False

                return resp.ok and "404" not in text

    async def create_ocs_user(
        self, username: str, password: str, groups: list[str]
    ) -> None:
        """Create a new Nextcloud user with the provisioning API."""
        url = self._url("ocs/v2.php/cloud/users")
        data = [("userid", username), ("password", password)]
        data += [("groups[]", group) for group in groups]

        log.debug("create_ocs_user url=%s groups=%s", url, groups)

        async with aiohttp.ClientSession(timeout=self.timeout) as session:
            async with session.post(
                url, headers=self.get_headers(ocs=True), data=data
            ) as resp:
                text = await resp.text()
                log.debug(
                    "create_ocs_user response status=%s body=%s",
                    resp.status,
                    text[:200],
                )

                statuscode = self._parse_ocs_status(text)
                if statuscode is None:
                    if resp.ok:
                        return
                    raise ProvisioningError(
                        f"OCS user creation failed (http={resp.status}): {text}"
                    )
                if statuscode != 100:
                    raise ProvisioningError(
                        f"OCS user creation failed (statuscode={statuscode}, "
                        f"http={resp.status}): {text}"
                    )

    async def disable_ocs_user(self, username: str) -> None:
        """Disable a Nextcloud user account via the provisioning API."""
        url = self._url(f"ocs/v1.php/cloud/users/{username}/disable")
        log.debug("disable_ocs_user url=%s", url)

        async with aiohttp.ClientSession(timeout=self.timeout) as session:
            async with session.put(url, headers=self.get_headers(ocs=True)) as resp:
                text = await resp.text()
                log.debug(
                    "disable_ocs_user response status=%s body=%s",
                    resp.status,
                    text[:200],
                )

                statuscode = self._parse_ocs_status(text)
                if statuscode is None:
                    if resp.ok:
                        return
                    raise ProvisioningError(
                        f"OCS disable failed (http={resp.status}): {text}"
                    )
                if statuscode != 100:
                    raise ProvisioningError(
                        f"OCS disable failed (statuscode={statuscode}, "
                        f"http={resp.status}): {text}"
                    )
