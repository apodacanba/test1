#!/usr/bin/env bash
# ============================================================
# Script de instalacion del Agente Reclutador IA
# Uso: chmod +x setup.sh && ./setup.sh
# ============================================================
set -e

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

echo -e "${CYAN}"
echo "╔══════════════════════════════════════════╗"
echo "║     AGENTE RECLUTADOR IA — SETUP         ║"
echo "╚══════════════════════════════════════════╝"
echo -e "${NC}"

# 1. Verificar Python 3.11+
echo -e "${YELLOW}[1/6] Verificando Python...${NC}"
python3 --version || { echo "Error: Python 3.11+ requerido"; exit 1; }

# 2. Entorno virtual
echo -e "${YELLOW}[2/6] Creando entorno virtual...${NC}"
python3 -m venv .venv
source .venv/bin/activate

# 3. Dependencias
echo -e "${YELLOW}[3/6] Instalando dependencias...${NC}"
pip install --upgrade pip -q
pip install -r requirements.txt -q
echo -e "${GREEN}Dependencias instaladas.${NC}"

# 4. Archivo .env
if [ ! -f .env ]; then
    echo -e "${YELLOW}[4/6] Creando archivo .env desde .env.example...${NC}"
    cp .env.example .env
    echo -e "${GREEN}Archivo .env creado. EDITA los valores antes de continuar.${NC}"
else
    echo -e "${GREEN}[4/6] Archivo .env ya existe.${NC}"
fi

# 5. Directorio de uploads
echo -e "${YELLOW}[5/6] Creando directorio de uploads...${NC}"
mkdir -p uploads
echo -e "${GREEN}Directorio uploads/ listo.${NC}"

# 6. Seed de la base de datos
echo -e "${YELLOW}[6/6] Poblando base de datos con vacantes de ejemplo...${NC}"
python3 database/seed.py
echo -e "${GREEN}Base de datos lista.${NC}"

echo ""
echo -e "${GREEN}══════════════════════════════════════════${NC}"
echo -e "${GREEN} Instalacion completada exitosamente!     ${NC}"
echo -e "${GREEN}══════════════════════════════════════════${NC}"
echo ""
echo "Proximos pasos:"
echo "  1. Edita el archivo .env con tus credenciales"
echo "  2. Para Google Calendar: coloca credentials.json en esta carpeta"
echo "  3. Inicia el servidor:"
echo -e "     ${CYAN}source .venv/bin/activate && python main.py${NC}"
echo ""
echo "Exponer con ngrok para Twilio (desarrollo):"
echo -e "     ${CYAN}ngrok http 8000${NC}"
echo "  Luego configura la URL en Twilio Sandbox:"
echo "     https://TU_URL_NGROK/webhook/whatsapp"
echo ""
