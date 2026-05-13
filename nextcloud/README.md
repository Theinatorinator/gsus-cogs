# Nextcloud Cog

A Red Discord Bot cog that provisions Nextcloud accounts via the Nextcloud OCS provisioning API.

```text
[p]set api nextcloud nextcloud_secret <base64-user-pass-or-basic-token>
```

The cog accepts either:
- a full Basic authorization header value starting with `Basic `, or
- a raw `username:password` credential string.

Optionally, configure a custom Nextcloud base URL:

```text
[p]set api nextcloud nextcloud_base_url https://admin.gsus.work
```

## Usage

Create a Nextcloud account for yourself:

```text
[p]nextcloud account new
```

Create a Nextcloud account for another member (admin use):

```text
[p]nextcloud account new <member>
```

## What it does

- Checks whether the Nextcloud account already exists.
- Generates a secure 16-byte URL-safe password.
- Maps Discord roles to Nextcloud groups.
- Creates the Nextcloud account via `ocs/v2.php/cloud/users`.
- Disables the account immediately via `ocs/v1.php/cloud/users/{user}/disable`.
- Sends the new credentials in a Discord DM.

## Notes

- No personal data is stored by this cog.
- `nextcloud_secret` must be an admin credential for your Nextcloud instance.
- Group membership is mapped from Discord role IDs to Nextcloud groups.
