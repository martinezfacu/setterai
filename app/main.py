"""
Servidor FastAPI: recibe webhooks de Instagram y despacha respuestas del Setter AI.

Endpoints:
  GET  /webhook          — verificación del webhook (requerido por Meta)
  POST /webhook          — eventos entrantes de Instagram (DMs)
  POST /admin/reload-kb  — recarga la base de conocimiento sin reiniciar
  GET  /admin/history/{user_id} — historial de un usuario (debugging)
"""
from __future__ import annotations

import hashlib
import hmac
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, PlainTextResponse

from app.ai_setter import AISetter
from app.config import settings
from app.database import create_tables, get_conversation_history, save_message
from app.instagram import InstagramClient

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

# ── Estado compartido de la aplicación ────────────────────────────────────────

ig_client: InstagramClient
setter: AISetter


@asynccontextmanager
async def lifespan(app: FastAPI):
    global ig_client, setter
    create_tables()
    ig_client = InstagramClient(settings.instagram_access_token)
    setter = AISetter()
    logger.info("Setter AI iniciado correctamente.")
    yield
    await ig_client.aclose()
    logger.info("Setter AI detenido.")


app = FastAPI(title="Instagram AI Setter", lifespan=lifespan)


# ── Utilidades ─────────────────────────────────────────────────────────────────

def _verify_signature(body: bytes, header_signature: str) -> bool:
    """Verifica la firma SHA-256 enviada por Meta."""
    expected = "sha256=" + hmac.new(
        settings.app_secret.encode(),
        body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, header_signature)


# ── Webhook ────────────────────────────────────────────────────────────────────

@app.get("/webhook", response_class=PlainTextResponse)
async def verify_webhook(
    hub_mode: str = Query(alias="hub.mode", default=""),
    hub_verify_token: str = Query(alias="hub.verify_token", default=""),
    hub_challenge: str = Query(alias="hub.challenge", default=""),
):
    """Endpoint de verificación requerido por Meta al registrar el webhook."""
    if hub_mode == "subscribe" and hub_verify_token == settings.webhook_verify_token:
        logger.info("Webhook verificado correctamente.")
        return hub_challenge
    logger.warning("Verificación de webhook fallida.")
    raise HTTPException(status_code=403, detail="Token de verificación inválido.")


@app.post("/webhook")
async def handle_webhook(request: Request):
    """Recibe eventos de Instagram y genera respuestas del Setter AI."""
    body = await request.body()

    # Verificar firma de Meta
    signature = request.headers.get("X-Hub-Signature-256", "")
    if not _verify_signature(body, signature):
        logger.warning("Firma inválida recibida en webhook.")
        raise HTTPException(status_code=403, detail="Firma inválida.")

    data = await request.json()

    # Solo procesar eventos de Instagram
    if data.get("object") != "instagram":
        return JSONResponse({"status": "ignored"})

    for entry in data.get("entry", []):
        for messaging in entry.get("messaging", []):
            await _process_messaging_event(messaging)

    # Meta espera una respuesta 200 rápida
    return JSONResponse({"status": "ok"})


async def _process_messaging_event(messaging: dict) -> None:
    sender_id: str = messaging.get("sender", {}).get("id", "")
    message: dict = messaging.get("message", {})
    text: str = message.get("text", "").strip()
    message_id: str = message.get("mid", "")

    # Ignorar mensajes vacíos, eco propio o mensajes eliminados
    if not text or sender_id == settings.instagram_user_id:
        return

    # Ignorar respuestas a stories (no es DM directo)
    if messaging.get("message", {}).get("reply_to"):
        logger.debug("Ignorando respuesta a story de %s", sender_id)
        # Si quieres procesarlas también, elimina este bloque

    logger.info("Mensaje recibido de %s: %.80s...", sender_id, text)

    # Persistir mensaje entrante (idempotente por message_id)
    save_message(sender_id, "user", text, message_id)

    # Cargar historial previo (sin el mensaje actual)
    history = get_conversation_history(sender_id, limit=settings.max_history_messages)
    # El historial ya incluye el mensaje que acabamos de guardar, así que
    # lo quitamos del final para pasarlo como `new_user_message`
    if history and history[-1]["role"] == "user" and history[-1]["content"] == text:
        history = history[:-1]

    # Generar respuesta
    response_text = await setter.generate_response(history, text)
    logger.info("Respuesta generada para %s: %.80s...", sender_id, response_text)

    # Enviar respuesta por Instagram
    await ig_client.send_message(sender_id, response_text)

    # Persistir respuesta
    save_message(sender_id, "assistant", response_text)


# ── Endpoints de administración ────────────────────────────────────────────────

@app.post("/admin/reload-kb")
async def reload_knowledge_base():
    """Recarga la base de conocimiento sin reiniciar el servidor."""
    setter.reload_knowledge_base()
    return {"status": "ok", "message": "Base de conocimiento recargada."}


@app.get("/admin/history/{instagram_user_id}")
async def get_history(instagram_user_id: str, limit: int = 50):
    """Devuelve el historial de un usuario (para debugging)."""
    history = get_conversation_history(instagram_user_id, limit=limit)
    return {"user_id": instagram_user_id, "messages": history}


@app.get("/health")
async def health():
    return {"status": "ok"}
