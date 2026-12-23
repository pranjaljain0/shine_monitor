"""Async API client helpers for the ShineMonitor cloud API."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import time
from typing import Any
from urllib.parse import quote

import aiohttp

from .const import API_BASE_URL, REQUEST_TIMEOUT_SECONDS

_LOGGER = logging.getLogger(__name__)


class ShineMonitorError(Exception):
    """Base exception for ShineMonitor API errors."""


class ShineMonitorAuthError(ShineMonitorError):
    """Raised when authentication or token validation fails."""


class ShineMonitorNoRecordError(ShineMonitorError):
    """Raised when the API reports ERR_NO_RECORD for a query."""


class ShineMonitorConnectionError(ShineMonitorError):
    """Raised when the API cannot be reached or returns an invalid response."""


def _sha1_hex(value: str) -> str:
    """Return the lowercase SHA-1 hex digest of a UTF-8 string."""
    return hashlib.sha1(value.encode("utf-8")).hexdigest()


def _make_salt() -> str:
    """Generate a millisecond epoch salt string."""
    return str(int(time.time() * 1000))


def _check_api_response(data: Any, context: str) -> Any:
    """Validate a ShineMonitor JSON response and return its 'dat' payload."""
    if not isinstance(data, dict):
        raise ShineMonitorConnectionError(
            f"Unexpected response payload for {context}: expected dict"
        )

    err = data.get("err")
    if err == 0:
        return data.get("dat")

    desc = str(data.get("desc", "UNKNOWN_ERROR"))
    if "ERR_NO_AUTH" in desc:
        raise ShineMonitorAuthError(f"{context} failed: {desc}")
    if desc == "ERR_NO_RECORD":
        raise ShineMonitorNoRecordError(f"{context} returned no record")
    raise ShineMonitorError(f"{context} failed: {desc}")


async def _get_json(
    session: aiohttp.ClientSession, url: str, context: str
) -> dict[str, Any]:
    """Perform an HTTP GET with timeout and parse the JSON response."""
    timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT_SECONDS)
    try:
        async with session.get(url, timeout=timeout) as response:
            if response.status != 200:
                raise ShineMonitorConnectionError(
                    f"{context} request failed with HTTP status {response.status}"
                )
            return await response.json(content_type=None)
    except ShineMonitorError:
        raise
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
        raise ShineMonitorConnectionError(
            f"Error during {context}: {err}"
        ) from err


async def authenticate(
    session: aiohttp.ClientSession,
    username: str,
    password: str,
    company_key: str,
) -> tuple[str, str]:
    """Authenticate with ShineMonitor and return (token, secret)."""
    salt = _make_salt()
    hashed_password = _sha1_hex(password)
    encoded_user = quote(str(username), safe="")
    encoded_key = quote(str(company_key), safe="")
    action = f"&action=auth&usr={encoded_user}&company-key={encoded_key}"
    sign = _sha1_hex(salt + hashed_password + action)
    url = f"{API_BASE_URL}?sign={sign}&salt={salt}{action}"

    payload = await _get_json(session, url, "authentication")
    if not isinstance(payload, dict) or payload.get("err") != 0:
        desc = payload.get("desc") if isinstance(payload, dict) else "INVALID_RESPONSE"
        raise ShineMonitorAuthError(f"Authentication failed: {desc}")

    dat = payload.get("dat") or {}
    token = dat.get("token")
    secret = dat.get("secret")
    if not token or not secret:
        raise ShineMonitorAuthError("Authentication response missing token or secret")

    return str(token), str(secret)


async def signed_request(
    session: aiohttp.ClientSession,
    token: str,
    secret: str,
    action: str,
    context: str | None = None,
) -> Any:
    """Execute a signed authenticated GET request and return the 'dat' field."""
    if not action.startswith("&"):
        action = f"&{action}"
    salt = _make_salt()
    sign = _sha1_hex(salt + secret + token + action)
    url = f"{API_BASE_URL}?sign={sign}&token={token}&salt={salt}{action}"

    label = context or action
    payload = await _get_json(session, url, label)
    return _check_api_response(payload, label)


async def fetch_plants(
    session: aiohttp.ClientSession,
    token: str,
    secret: str,
) -> list[dict[str, Any]]:
    """Fetch the list of solar plants associated with the authenticated account."""
    dat = await signed_request(
        session, token, secret, "&action=queryPlants", "queryPlants"
    )
    if isinstance(dat, dict):
        plants = dat.get("plant")
        if isinstance(plants, list):
            return plants
    raise ShineMonitorError("Failed to fetch plants: unexpected response format")
