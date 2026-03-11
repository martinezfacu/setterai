"""
Prueba el Setter AI de forma interactiva desde la terminal, sin necesidad de Instagram.

Simula una conversación completa usando el historial en memoria.

Uso:
  python scripts/test_setter.py
  python scripts/test_setter.py --user-id test_user_001
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

# Cargar variables de entorno desde .env
from dotenv import load_dotenv
load_dotenv()

from app.ai_setter import AISetter


async def run_interactive(user_id: str) -> None:
    setter = AISetter()
    history: list[dict] = []

    print("=" * 60)
    print("  Setter AI — Modo de prueba interactivo")
    print("  Escribe 'salir' para terminar")
    print("  Escribe 'reload' para recargar la base de conocimiento")
    print("  Escribe 'historial' para ver la conversación")
    print("=" * 60)
    print()

    while True:
        try:
            user_input = input("👤 Prospecto: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nSesión terminada.")
            break

        if not user_input:
            continue

        if user_input.lower() == "salir":
            print("Sesión terminada.")
            break

        if user_input.lower() == "reload":
            setter.reload_knowledge_base()
            print("[Base de conocimiento recargada]\n")
            continue

        if user_input.lower() == "historial":
            print("\n--- Historial ---")
            for msg in history:
                label = "👤 Prospecto" if msg["role"] == "user" else "✍️  Setter"
                print(f"{label}: {msg['content']}")
            print("-----------------\n")
            continue

        # Añadir al historial local
        history.append({"role": "user", "content": user_input})

        print("✍️  Setter: ", end="", flush=True)
        response = await setter.generate_response(history[:-1], user_input)
        print(response)
        print()

        history.append({"role": "assistant", "content": response})


def main() -> None:
    parser = argparse.ArgumentParser(description="Prueba interactiva del Setter AI.")
    parser.add_argument("--user-id", default="test_user", help="ID ficticio del prospecto")
    args = parser.parse_args()

    asyncio.run(run_interactive(args.user_id))


if __name__ == "__main__":
    main()
