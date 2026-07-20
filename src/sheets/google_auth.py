"""Google API authentication using service account credentials.

Handles loading the service account JSON, constructing credentials,
and returning an authorized gspread client. No business logic — only
authentication concerns.
"""

from __future__ import annotations

from pathlib import Path

from loguru import logger


def get_gspread_client(credentials_path: str | Path) -> object:
    """Return an authorized gspread client from a service account JSON.

    Args:
        credentials_path: Path to the Google service account JSON file.

    Returns:
        Authorized gspread.Client instance.

    Raises:
        FileNotFoundError: If the credentials file does not exist.
        ImportError: If gspread is not installed.
    """
    try:
        import gspread
        from google.oauth2.service_account import Credentials
    except ImportError as exc:
        raise ImportError(
            "gspread and google-auth are required for Google Sheets. "
            "Install with: pip install gspread google-auth"
        ) from exc

    creds_path = Path(credentials_path)
    if not creds_path.exists():
        raise FileNotFoundError(
            f"Google credentials file not found: {creds_path}"
        )

    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive",
    ]

    credentials = Credentials.from_service_account_file(
        str(creds_path), scopes=scopes
    )

    client = gspread.authorize(credentials)
    logger.info("Authenticated with Google Sheets using {}", creds_path.name)
    return client
