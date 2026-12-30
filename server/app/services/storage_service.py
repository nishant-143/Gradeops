"""
Supabase Storage helpers.

The buckets are private, so files are read with the service role key and shown
to the browser through links that expire.
"""

import logging
import re
from typing import Dict, Iterable, Tuple
from urllib.parse import unquote, urlparse

import httpx

from app.core.supabase import supabase

logger = logging.getLogger(__name__)

SIGNED_URL_SECONDS = 3600


def parse_storage_url(url: str) -> Tuple[str, str] | None:
    """Return (bucket, object path) for one of our storage URLs, else None."""
    match = re.search(r"/storage/v1/object/(?:public|sign|authenticated)/([^/]+)/(.+)$", urlparse(url or "").path)
    if not match:
        return None
    return match.group(1), unquote(match.group(2))


class StorageService:
    @staticmethod
    def upload(bucket: str, path: str, content: bytes, content_type: str) -> str:
        """Upload a file and return the URL to store in the database."""
        files = supabase.storage.from_(bucket)
        files.upload(path=path, file=content, file_options={"content-type": content_type})
        return files.get_public_url(path)

    @staticmethod
    def download(url: str) -> bytes:
        location = parse_storage_url(url)
        if location:
            bucket, path = location
            return supabase.storage.from_(bucket).download(path)
        if not (url or "").startswith(("http://", "https://")):
            raise RuntimeError("The file was never stored, please upload it again")
        response = httpx.get(url, timeout=30, follow_redirects=True)
        response.raise_for_status()
        return response.content

    @staticmethod
    def sign_urls(urls: Iterable[str]) -> Dict[str, str]:
        """Map each stored URL to one the browser can open. Unknown URLs map to themselves."""
        result = {url: url for url in urls}
        by_bucket: Dict[str, Dict[str, str]] = {}
        for url in result:
            location = parse_storage_url(url)
            if location:
                by_bucket.setdefault(location[0], {})[location[1]] = url
        for bucket, paths in by_bucket.items():
            try:
                signed = supabase.storage.from_(bucket).create_signed_urls(list(paths), SIGNED_URL_SECONDS)
            except Exception as exc:
                logger.warning("Could not sign %d links in %s: %s", len(paths), bucket, exc)
                continue
            for item in signed:
                if item.get("signedURL") and item.get("path") in paths:
                    result[paths[item["path"]]] = item["signedURL"]
        return result
