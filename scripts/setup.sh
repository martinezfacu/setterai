#!/bin/bash
# Setup inicial del proyecto Setter AI
set -e

echo "==> Instalando dependencias..."
pip install -r requirements.txt

echo "==> Creando archivo .env desde el template..."
if [ ! -f .env ]; then
    cp .env.example .env
    echo "    Archivo .env creado. EDÍTALO con tus credenciales antes de iniciar."
else
    echo "    .env ya existe, no se sobreescribe."
fi

echo "==> Inicializando la base de datos..."
python -c "
import sys; sys.path.insert(0, '.')
from dotenv import load_dotenv; load_dotenv()
from app.database import create_tables; create_tables()
print('    Base de datos inicializada.')
"

echo ""
echo "✅  Setup completado."
echo ""
echo "Próximos pasos:"
echo "  1. Edita .env con tus credenciales de Anthropic y Meta"
echo "  2. Edita knowledge_base/offer.md con tu oferta real"
echo "  3. Edita knowledge_base/style_guide.md con tu estilo de comunicación"
echo "  4. Agrega conversaciones reales en knowledge_base/conversations/"
echo "  5. Prueba el setter: python scripts/test_setter.py"
echo "  6. Inicia el servidor: uvicorn app.main:app --host 0.0.0.0 --port 8000"
echo "  7. Expón el servidor con ngrok o similar para configurar el webhook de Meta"
