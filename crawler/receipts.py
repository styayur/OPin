"""Small, replayable attestations. A request clock alone never establishes a fact."""

import json
import os
import re
from datetime import UTC, timedelta
from email.utils import parsedate_to_datetime
from hashlib import sha256
from urllib.parse import urlsplit

from crawler import __version__


def retry_at(value, now):
    if not value:
        return None
    try:
        stamp = (
            now + timedelta(seconds=int(value))
            if value.isascii() and value.isdigit()
            else parsedate_to_datetime(value)
        )
        return stamp.astimezone(UTC).isoformat() if stamp.tzinfo and stamp > now else None
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def provenance():
    sha = os.environ.get("GITHUB_SHA", "")
    return dict(parser=__version__, build=sha if re.fullmatch("[0-9a-f]{40}", sha) else "local")


def transport(url, status, requested, media, digest=None):
    # Only metadata, no arbitrary headers, credentials, query values or response body.
    parts = urlsplit(url)
    clean = f"https://{parts.hostname}{parts.path}"
    return dict(
        requested=requested,
        final_url=clean,
        status=status,
        media=media if re.fullmatch(r"[a-z0-9.+-]+/[a-z0-9.+-]+", media) else None,
        sha256=digest,
    )
