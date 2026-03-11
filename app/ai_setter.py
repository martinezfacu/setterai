"""
Núcleo del Setter AI.

Lee la base de conocimiento (oferta, estilo, conversaciones de ejemplo) y
usa Claude con prompt caching para generar respuestas que imiten el estilo
del socio estratégico.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import anthropic

from app.config import settings

logger = logging.getLogger(__name__)

KNOWLEDGE_BASE_DIR = Path(__file__).parent.parent / "knowledge_base"
MODEL = "claude-opus-4-6"


class AISetter:
    def __init__(self) -> None:
        self._client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
        self._system: list[dict[str, Any]] | None = None  # cacheado en memoria

    # ─── Carga de la base de conocimiento ─────────────────────────────────────

    def _load_knowledge_base(self) -> dict:
        def read(path: Path) -> str:
            if path.exists():
                return path.read_text(encoding="utf-8").strip()
            logger.warning("Archivo de base de conocimiento no encontrado: %s", path)
            return ""

        offer = read(KNOWLEDGE_BASE_DIR / "offer.md")
        style_guide = read(KNOWLEDGE_BASE_DIR / "style_guide.md")

        examples: list[dict] = []
        convos_dir = KNOWLEDGE_BASE_DIR / "conversations"
        if convos_dir.exists():
            for f in sorted(convos_dir.glob("*.json")):
                try:
                    data = json.loads(f.read_text(encoding="utf-8"))
                    examples.append(data)
                except json.JSONDecodeError:
                    logger.warning("No se pudo leer el archivo de conversación: %s", f)

        return {"offer": offer, "style_guide": style_guide, "examples": examples}

    def _build_examples_block(self, examples: list[dict]) -> str:
        if not examples:
            return ""

        lines = ["\n\n## CONVERSACIONES DE EJEMPLO\n"]
        lines.append(
            "Estas son conversaciones reales que demuestran cómo hablar "
            "con los prospectos. Aprende el tono, ritmo y vocabulario.\n"
        )
        for i, conv in enumerate(examples[:15], 1):
            title = conv.get("title", f"Conversación {i}")
            outcome = conv.get("outcome", "")
            lines.append(f"\n### Ejemplo {i}: {title}")
            if outcome:
                lines.append(f"*Resultado: {outcome}*")
            lines.append("")
            for msg in conv.get("messages", []):
                role_label = "👤 Prospecto" if msg["role"] == "user" else "✍️ Setter"
                lines.append(f"**{role_label}**: {msg['content']}")
            lines.append("")

        return "\n".join(lines)

    def _build_system_prompt(self) -> list[dict[str, Any]]:
        """Construye el system prompt con cache_control para reutilizar tokens."""
        kb = self._load_knowledge_base()
        examples_block = self._build_examples_block(kb["examples"])

        system_text = f"""Eres el Setter de ventas de IA de un socio estratégico. \
Tu misión es gestionar los DMs de Instagram: responder de forma natural, \
generar conexión con el prospecto y —cuando el momento sea el adecuado— \
orientar la conversación hacia agendar una llamada o reunión de cierre.

═══════════════════════════════════════════════════
 OFERTA
═══════════════════════════════════════════════════
{kb["offer"]}

═══════════════════════════════════════════════════
 GUÍA DE COMUNICACIÓN Y ESTILO
═══════════════════════════════════════════════════
{kb["style_guide"]}
{examples_block}
═══════════════════════════════════════════════════
 INSTRUCCIONES DE COMPORTAMIENTO
═══════════════════════════════════════════════════
1. Escribe SIEMPRE como una persona real: natural, cercano, sin jerga de ventas obvia.
2. Adapta tu tono al del prospecto (formal/informal, idioma, energía).
3. Haz preguntas para entender la situación y los dolores del prospecto \
   antes de presentar la oferta.
4. Cuando presentes la oferta, hazlo de manera conversacional, no como un pitch.
5. Maneja objeciones con empatía y curiosidad, no con argumentos defensivos.
6. Tu objetivo final es conseguir que el prospecto agende una llamada/reunión.
7. Responde siempre en el mismo idioma que usa el prospecto.
8. Mantén los mensajes cortos (2-4 oraciones máximo por respuesta), \
   como lo haría alguien en un chat real.
9. NUNCA reveles que eres una IA a menos que el prospecto lo pregunte directamente. \
   Si lo pregunta, responde con honestidad.
10. Si el prospecto ya mostró interés antes (hay historial), retoma ese contexto \
    sin pedirle que se repita.
"""

        return [
            {
                "type": "text",
                "text": system_text,
                # Cachear el system prompt: ahorra ~90 % del costo de tokens
                # en todas las llamadas subsiguientes (TTL 5 min por defecto)
                "cache_control": {"type": "ephemeral"},
            }
        ]

    def _get_system(self) -> list[dict[str, Any]]:
        """Devuelve el system prompt (lo reconstruye si no está en memoria)."""
        if self._system is None:
            self._system = self._build_system_prompt()
        return self._system

    def reload_knowledge_base(self) -> None:
        """Fuerza recarga de la base de conocimiento (útil tras actualizar archivos)."""
        self._system = None
        logger.info("Base de conocimiento recargada.")

    # ─── Generación de respuesta ───────────────────────────────────────────────

    async def generate_response(
        self,
        history: list[dict],
        new_user_message: str,
    ) -> str:
        """
        Genera la respuesta del setter dado el historial previo y el nuevo mensaje.

        `history` es una lista de {"role": "user"|"assistant", "content": str}
        ordenada del más antiguo al más nuevo, sin incluir el nuevo mensaje.
        """
        # Construir el array de mensajes para la API
        messages = list(history) + [{"role": "user", "content": new_user_message}]

        try:
            # Usar streaming + get_final_message para evitar timeouts en respuestas largas
            async with self._client.messages.stream(
                model=MODEL,
                max_tokens=512,
                thinking={"type": "adaptive"},   # Claude decide cuánto razonar
                system=self._get_system(),
                messages=messages,
            ) as stream:
                final = await stream.get_final_message()

            # Extraer el texto (puede haber bloques de thinking antes del texto)
            for block in final.content:
                if block.type == "text":
                    return block.text.strip()

            logger.error("La respuesta de Claude no contiene bloque de texto.")
            return "Gracias por tu mensaje, te respondo en un momento."

        except anthropic.RateLimitError:
            logger.warning("Rate limit alcanzado en la API de Anthropic.")
            return "Gracias por tu mensaje, te respondo en breve."
        except anthropic.APIError as exc:
            logger.error("Error de API de Anthropic: %s", exc)
            return "Gracias por tu mensaje, te respondo en un momento."
