"""
Cliente para la Instagram Messaging API (Meta Graph API).
Envía y consulta mensajes del DM de una cuenta Business/Creator.
"""
from __future__ import annotations

import logging

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

GRAPH_URL = f"https://graph.facebook.com/{settings.instagram_api_version}"


class InstagramClient:
    def __init__(self, access_token: str) -> None:
        self._token = access_token
        self._client = httpx.AsyncClient(timeout=15.0)

    async def send_message(self, recipient_id: str, text: str) -> dict:
        """
        Envía un mensaje de texto al usuario de Instagram.
        Si el texto supera 1000 caracteres lo divide en fragmentos.
        """
        chunks = _split_text(text, max_length=1000)
        last_response: dict = {}
        for chunk in chunks:
            last_response = await self._send_chunk(recipient_id, chunk)
        return last_response

    async def _send_chunk(self, recipient_id: str, text: str) -> dict:
        payload = {
            "recipient": {"id": recipient_id},
            "message": {"text": text},
        }
        resp = await self._client.post(
            f"{GRAPH_URL}/me/messages",
            params={"access_token": self._token},
            json=payload,
        )
        if resp.status_code != 200:
            logger.error(
                "Error enviando mensaje a %s: %s %s",
                recipient_id,
                resp.status_code,
                resp.text,
            )
            resp.raise_for_status()
        return resp.json()

    async def get_user_profile(self, user_id: str) -> dict:
        """Obtiene nombre e info básica del usuario (requiere permiso instagram_manage_messages)."""
        resp = await self._client.get(
            f"{GRAPH_URL}/{user_id}",
            params={
                "fields": "name,profile_pic",
                "access_token": self._token,
            },
        )
        if resp.status_code != 200:
            return {}
        return resp.json()

    async def aclose(self) -> None:
        await self._client.aclose()


def _split_text(text: str, max_length: int = 1000) -> list[str]:
    """Divide el texto en fragmentos sin cortar palabras."""
    if len(text) <= max_length:
        return [text]

    chunks: list[str] = []
    while text:
        if len(text) <= max_length:
            chunks.append(text)
            break
        # Busca el último espacio dentro del límite
        cut = text.rfind(" ", 0, max_length)
        if cut == -1:
            cut = max_length
        chunks.append(text[:cut])
        text = text[cut:].lstrip()
    return chunks
