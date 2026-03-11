"""
Importa conversaciones históricas de Instagram al historial del Setter AI.

Formatos soportados:
  - JSON: lista de mensajes exportados por la app de Instagram
  - CSV:  columnas  timestamp, sender_id, text

Uso:
  python scripts/import_conversations.py --file export.json --user-id 123456789
  python scripts/import_conversations.py --file export.csv  --user-id 123456789 --format csv
  python scripts/import_conversations.py --dir ./exports/   --user-id 123456789
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime
from pathlib import Path

# Añadir el directorio raíz al path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.database import Message, SessionLocal, create_tables


def _save_messages(rows: list[dict], instagram_user_id: str) -> int:
    """Inserta mensajes en la BD. Devuelve el número de mensajes importados."""
    create_tables()
    db = SessionLocal()
    count = 0
    try:
        for row in rows:
            # Ignorar si ya existe por message_id
            mid = row.get("message_id") or row.get("mid")
            if mid:
                exists = db.query(Message).filter_by(message_id=mid).first()
                if exists:
                    continue

            msg = Message(
                instagram_user_id=instagram_user_id,
                role=row["role"],
                content=row["content"],
                message_id=mid,
                created_at=row.get("created_at", datetime.utcnow()),
            )
            db.add(msg)
            count += 1

        db.commit()
    finally:
        db.close()

    return count


# ─── Parsers por formato ───────────────────────────────────────────────────────

def parse_instagram_json(path: Path, my_user_id: str) -> list[dict]:
    """
    Parsea el JSON exportado directamente por Instagram (Configuración → Tus datos).
    Estructura esperada: lista de threads, cada uno con lista de mensajes.
    """
    data = json.loads(path.read_text(encoding="utf-8"))
    rows: list[dict] = []

    # El export de Instagram puede ser una lista de mensajes o un dict con "messages"
    messages_raw = data if isinstance(data, list) else data.get("messages", [])

    for msg in messages_raw:
        sender = str(msg.get("sender_id", msg.get("sender", {}).get("id", "")))
        content = msg.get("content", msg.get("text", "")).strip()
        if not content:
            continue

        role = "user" if sender != my_user_id else "assistant"
        ts_raw = msg.get("timestamp_ms", msg.get("timestamp"))
        if ts_raw:
            ts = datetime.utcfromtimestamp(int(ts_raw) / 1000) if str(ts_raw).isdigit() else datetime.fromisoformat(ts_raw)
        else:
            ts = datetime.utcnow()

        rows.append({
            "role": role,
            "content": content,
            "created_at": ts,
            "message_id": msg.get("mid") or msg.get("id"),
        })

    # Ordenar cronológicamente
    rows.sort(key=lambda r: r["created_at"])
    return rows


def parse_csv(path: Path, my_user_id: str) -> list[dict]:
    """
    Parsea un CSV con columnas: timestamp, sender_id, text
    (y opcionalmente: message_id)
    """
    rows: list[dict] = []
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            sender = str(row.get("sender_id", "")).strip()
            content = row.get("text", row.get("content", "")).strip()
            if not content:
                continue

            role = "user" if sender != my_user_id else "assistant"
            ts_raw = row.get("timestamp", "")
            try:
                ts = datetime.fromisoformat(ts_raw) if ts_raw else datetime.utcnow()
            except ValueError:
                ts = datetime.utcnow()

            rows.append({
                "role": role,
                "content": content,
                "created_at": ts,
                "message_id": row.get("message_id") or row.get("mid"),
            })

    rows.sort(key=lambda r: r["created_at"])
    return rows


def parse_simple_json(path: Path) -> list[dict]:
    """
    Parsea un JSON simple con formato:
    [{"role": "user", "content": "..."}, {"role": "assistant", "content": "..."}]
    """
    data = json.loads(path.read_text(encoding="utf-8"))
    messages = data if isinstance(data, list) else data.get("messages", [])
    return [
        {"role": m["role"], "content": m["content"], "created_at": datetime.utcnow()}
        for m in messages
        if m.get("role") in ("user", "assistant") and m.get("content")
    ]


# ─── CLI ──────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Importa conversaciones históricas al Setter AI.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--file", type=Path, help="Archivo único a importar")
    group.add_argument("--dir", type=Path, help="Directorio con múltiples archivos")
    parser.add_argument("--user-id", required=True, help="ID de Instagram del prospecto (contraparte)")
    parser.add_argument("--my-id", default="", help="Tu propio ID de Instagram (para detectar rol)")
    parser.add_argument("--format", choices=["auto", "instagram_json", "csv", "simple_json"],
                        default="auto", help="Formato del archivo")
    args = parser.parse_args()

    files: list[Path] = []
    if args.file:
        files = [args.file]
    else:
        files = sorted(args.dir.glob("*"))

    total = 0
    for f in files:
        suffix = f.suffix.lower()
        fmt = args.format

        if fmt == "auto":
            if suffix == ".csv":
                fmt = "csv"
            else:
                fmt = "instagram_json"  # intenta IG primero, luego simple

        try:
            if fmt == "csv":
                rows = parse_csv(f, args.my_id)
            elif fmt == "simple_json":
                rows = parse_simple_json(f)
            else:
                try:
                    rows = parse_instagram_json(f, args.my_id)
                except (KeyError, TypeError):
                    rows = parse_simple_json(f)

            count = _save_messages(rows, args.user_id)
            print(f"[OK] {f.name}: {count} mensajes importados.")
            total += count

        except Exception as exc:
            print(f"[ERROR] {f.name}: {exc}")

    print(f"\nTotal importado: {total} mensajes.")


if __name__ == "__main__":
    main()
