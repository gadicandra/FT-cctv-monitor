# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Resolve an RTSP camera's credential placeholder into a real URL
(credentials never live in the database or the logs).

Credentials never live in the database -- a camera's `source_url` holds
a template with a `{credential}` placeholder (e.g.
"rtsps://192.0.2.10:7441/{credential}?enableSrtp"), and `credential_ref`
names the environment variable that holds the actual secret. Resolution
happens here, in memory, at connection time -- the resolved URL is never
logged, never persisted, and never returned from any endpoint.
"""
import os

CREDENTIAL_PLACEHOLDER = "{credential}"


class CredentialResolutionError(Exception):
    """Raised when a camera's credential_ref doesn't resolve to a set
    environment variable."""


def resolve_rtsp_url(source_url: str, credential_ref: str | None) -> str:
    """Substitute CREDENTIAL_PLACEHOLDER in source_url with the value of
    the environment variable named by credential_ref.

    A file-source camera (or an RTSP camera with no secret to inject) has
    no credential_ref -- source_url is returned unchanged.
    """
    if credential_ref is None:
        return source_url

    secret = os.environ.get(credential_ref)
    if not secret:
        raise CredentialResolutionError(
            f"Environment variable '{credential_ref}' is not set (or is empty)"
        )
    return source_url.replace(CREDENTIAL_PLACEHOLDER, secret)
