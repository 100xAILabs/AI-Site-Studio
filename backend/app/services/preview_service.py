"""
Preview service — generates watermarked preview images using Pillow.
"""

import io
import asyncio
import http.client
import ipaddress
import socket
import ssl
import uuid
import textwrap
from datetime import datetime, timezone, timedelta
from typing import Optional
from urllib.parse import urlsplit, urlunsplit

from PIL import Image, ImageDraw, ImageFont, ImageFilter
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.storage import storage
from app.models.preview_session import PreviewSession
from app.repositories.template_repo import TemplateRepository


_MAX_PREVIEW_IMAGE_BYTES = 10 * 1024 * 1024
_PREVIEW_FETCH_TIMEOUT_SECONDS = 10


def _resolve_public_ips(hostname: str, port: int) -> list[str]:
    try:
        results = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ValueError("Could not resolve thumbnail hostname.") from exc

    addresses = list(dict.fromkeys(result[4][0] for result in results))
    if not addresses:
        raise ValueError("Thumbnail hostname resolved to no addresses.")

    for address in addresses:
        parsed_address = ipaddress.ip_address(address)
        if not parsed_address.is_global:
            raise ValueError("SSRF blocked: thumbnail host resolved to a non-public address.")
    return addresses


class _PinnedHTTPConnection(http.client.HTTPConnection):
    def __init__(self, host: str, port: int, connect_ip: str):
        super().__init__(host, port, timeout=_PREVIEW_FETCH_TIMEOUT_SECONDS)
        self.connect_ip = connect_ip

    def connect(self) -> None:
        self.sock = socket.create_connection((self.connect_ip, self.port), self.timeout)


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host: str, port: int, connect_ip: str):
        super().__init__(host, port, timeout=_PREVIEW_FETCH_TIMEOUT_SECONDS, context=ssl.create_default_context())
        self.connect_ip = connect_ip

    def connect(self) -> None:
        raw_socket = socket.create_connection((self.connect_ip, self.port), self.timeout)
        try:
            self.sock = self._context.wrap_socket(raw_socket, server_hostname=self.host)
        except Exception:
            raw_socket.close()
            raise


def _fetch_public_image(url: str) -> bytes:
    if "\r" in url or "\n" in url:
        raise ValueError("Invalid thumbnail URL.")

    parsed = urlsplit(url)
    scheme = parsed.scheme.lower()
    if scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Invalid thumbnail URL.")

    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError("Invalid thumbnail URL port.") from exc
    if port is None:
        port = 443 if scheme == "https" else 80
    if not 1 <= port <= 65535:
        raise ValueError("Invalid thumbnail URL port.")

    hostname = parsed.hostname.rstrip(".")
    try:
        hostname = hostname.encode("idna").decode("ascii")
    except UnicodeError as exc:
        raise ValueError("Invalid thumbnail hostname.") from exc

    addresses = _resolve_public_ips(hostname, port)
    request_target = urlunsplit(("", "", parsed.path or "/", parsed.query, ""))

    last_error: Exception | None = None
    for address in addresses:
        connection = (
            _PinnedHTTPSConnection(hostname, port, address)
            if scheme == "https"
            else _PinnedHTTPConnection(hostname, port, address)
        )
        try:
            connection.request(
                "GET",
                request_target,
                headers={
                    "Accept": "image/*",
                    "Accept-Encoding": "identity",
                    "Connection": "close",
                },
            )
            response = connection.getresponse()
            if response.status != 200:
                raise ValueError("Thumbnail server returned an unsuccessful response.")
            content_type = (response.getheader("Content-Type") or "").split(";", 1)[0].strip().lower()
            if not content_type.startswith("image/"):
                raise ValueError("Thumbnail server did not return an image.")

            image_bytes = response.read(_MAX_PREVIEW_IMAGE_BYTES + 1)
            if len(image_bytes) > _MAX_PREVIEW_IMAGE_BYTES:
                raise ValueError("Thumbnail image exceeds the allowed size.")
            if not image_bytes:
                raise ValueError("Thumbnail server returned an empty image.")
            return image_bytes
        except (OSError, http.client.HTTPException) as exc:
            last_error = exc
        finally:
            connection.close()

    raise ValueError("Could not fetch thumbnail from its validated public address.") from last_error


class PreviewService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.template_repo = TemplateRepository(db)

    async def create_session(
        self,
        template_id: uuid.UUID,
        business_data: dict,
        user_email: Optional[str] = None,
        is_ai_filled: bool = False,
    ) -> PreviewSession:
        """Create a preview session record."""
        template = await self.template_repo.get_by_id(template_id)
        if not template:
            from fastapi import HTTPException
            raise HTTPException(status_code=404, detail="Template not found")

        session = PreviewSession(
            template_id=template_id,
            user_email=user_email,
            business_data=business_data,
            is_ai_filled=is_ai_filled,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
        )
        self.db.add(session)
        await self.db.flush()
        await self.db.refresh(session)
        return session

    def apply_watermark(
        self,
        image_bytes: bytes,
        user_email: Optional[str] = None,
        opacity: int = 38,  # ~15% of 255
    ) -> bytes:
        """
        Apply a diagonal tiled watermark to a preview image.

        Watermark text: "SITE STUDIO  PREVIEW ONLY  <email>"
        Opacity: ~15% (38/255)
        """
        img = Image.open(io.BytesIO(image_bytes)).convert("RGBA")
        width, height = img.size

        # Create a transparent watermark layer
        watermark_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(watermark_layer)

        # Try to load a font, fall back to default
        try:
            font_large = ImageFont.truetype("arial.ttf", 36)
            font_small = ImageFont.truetype("arial.ttf", 20)
        except OSError:
            font_large = ImageFont.load_default()
            font_small = ImageFont.load_default()

        watermark_lines = ["SITE STUDIO", "PREVIEW ONLY"]
        if user_email:
            watermark_lines.append(user_email)

        watermark_text = "\n".join(watermark_lines)

        # Tile the watermark diagonally
        tile_size = 400
        for x in range(-tile_size, width + tile_size, tile_size):
            for y in range(-tile_size, height + tile_size, tile_size):
                # Create a small rotated tile
                tile = Image.new("RGBA", (tile_size, tile_size), (0, 0, 0, 0))
                tile_draw = ImageDraw.Draw(tile)
                tile_draw.text(
                    (10, tile_size // 3),
                    watermark_text,
                    font=font_large,
                    fill=(200, 200, 200, opacity),
                    align="center",
                )
                rotated = tile.rotate(45, expand=False)
                watermark_layer.paste(rotated, (x, y), rotated)

        # Composite onto original
        result = Image.alpha_composite(img, watermark_layer).convert("RGB")

        # Return as bytes
        output = io.BytesIO()
        result.save(output, format="JPEG", quality=90)
        return output.getvalue()

    async def generate_preview_screenshot(
        self,
        session_id: uuid.UUID,
        template_thumbnail_url: str,
        user_email: Optional[str] = None,
    ) -> str:
        """
        For Phase 1: applies watermark to the template thumbnail.
        Phase 2 will use headless browser screenshot of actual rendered template.
        """
        image_bytes = await asyncio.to_thread(_fetch_public_image, template_thumbnail_url)

        # Apply watermark in thread worker without baking user email into public thumbnail
        watermarked = await asyncio.to_thread(self.apply_watermark, image_bytes, user_email=None)
        url = await storage.upload_file(
            self.db,
            watermarked,
            folder=f"previews/{session_id}",
            original_filename="preview.jpg",
            content_type="image/jpeg",
        )
        return url
