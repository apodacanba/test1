"""
Agente Reclutador IA — Punto de entrada principal.

Arquitectura:
  WhatsApp (Twilio) --webhook--> FastAPI ---> Claude AI Agent
                                         |
                                         +-> SQLite (candidatos, vacantes, aplicaciones)
                                         |
                                         +-> Google Calendar (entrevistas)
                                         |
                                         +-> Admin REST API (RH humano)
"""
import logging
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from config import settings
from database.db import init_db
from routers.webhook import router as webhook_router
from routers.admin import router as admin_router

# ─────────────────────────────────────────────
# Logging
# ─────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
)
logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# Aplicacion FastAPI
# ─────────────────────────────────────────────
app = FastAPI(
    title="Agente Reclutador IA",
    description=(
        "Agente de reclutamiento impulsado por Claude AI que atiende prospectos "
        "via WhatsApp, recibe CVs, extrae informacion y gestiona el proceso "
        "de seleccion incluyendo agenda en Google Calendar."
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─────────────────────────────────────────────
# Routers
# ─────────────────────────────────────────────
app.include_router(webhook_router)
app.include_router(admin_router)


# ─────────────────────────────────────────────
# Eventos de inicio
# ─────────────────────────────────────────────
@app.on_event("startup")
async def startup():
    await init_db()
    logger.info("Base de datos inicializada.")
    logger.info(f"Empresa: {settings.company_name}")
    logger.info(f"URL publica: {settings.public_url}")
    logger.info(f"Numero WhatsApp: {settings.twilio_whatsapp_number}")


# ─────────────────────────────────────────────
# Pagina de inicio / panel basico
# ─────────────────────────────────────────────
@app.get("/", response_class=HTMLResponse)
async def root():
    return """
<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Agente Reclutador IA</title>
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body { font-family: 'Segoe UI', sans-serif; background: #0f172a; color: #e2e8f0; min-height: 100vh; display: flex; align-items: center; justify-content: center; }
    .card { background: #1e293b; border-radius: 16px; padding: 40px; max-width: 700px; width: 100%; box-shadow: 0 25px 50px rgba(0,0,0,0.5); }
    h1 { font-size: 2rem; color: #38bdf8; margin-bottom: 8px; }
    .subtitle { color: #94a3b8; margin-bottom: 32px; }
    .badge { display: inline-block; background: #22c55e; color: #fff; border-radius: 999px; padding: 4px 14px; font-size: 0.8rem; margin-bottom: 24px; }
    .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-bottom: 32px; }
    .item { background: #0f172a; border-radius: 10px; padding: 18px; border: 1px solid #334155; }
    .item h3 { color: #7dd3fc; font-size: 0.85rem; text-transform: uppercase; letter-spacing: 1px; margin-bottom: 8px; }
    .item p { font-size: 0.9rem; color: #cbd5e1; }
    .links { display: flex; flex-wrap: wrap; gap: 12px; }
    a.btn { background: #0ea5e9; color: #fff; padding: 10px 20px; border-radius: 8px; text-decoration: none; font-size: 0.9rem; transition: background 0.2s; }
    a.btn:hover { background: #0284c7; }
    a.btn.outline { background: transparent; border: 1px solid #475569; color: #94a3b8; }
    a.btn.outline:hover { border-color: #7dd3fc; color: #7dd3fc; }
    .flow { margin-top: 24px; padding: 20px; background: #0f172a; border-radius: 10px; border: 1px solid #334155; }
    .flow h3 { color: #a78bfa; margin-bottom: 12px; }
    .flow ol { padding-left: 20px; }
    .flow li { color: #cbd5e1; margin-bottom: 6px; font-size: 0.88rem; }
  </style>
</head>
<body>
  <div class="card">
    <h1>Agente Reclutador IA</h1>
    <p class="subtitle">Powered by Claude AI · WhatsApp · Google Calendar</p>
    <span class="badge">Sistema activo</span>
    <div class="grid">
      <div class="item">
        <h3>WhatsApp Webhook</h3>
        <p>POST /webhook/whatsapp</p>
      </div>
      <div class="item">
        <h3>API de Administracion</h3>
        <p>GET/POST /admin/*</p>
      </div>
      <div class="item">
        <h3>Documentacion</h3>
        <p>Swagger UI disponible</p>
      </div>
      <div class="item">
        <h3>Dashboard</h3>
        <p>GET /admin/dashboard</p>
      </div>
    </div>
    <div class="links">
      <a class="btn" href="/docs">Swagger UI</a>
      <a class="btn" href="/admin/dashboard">Dashboard</a>
      <a class="btn outline" href="/admin/candidates">Candidatos</a>
      <a class="btn outline" href="/admin/jobs">Vacantes</a>
    </div>
    <div class="flow">
      <h3>Flujo del Agente</h3>
      <ol>
        <li>Prospecto escribe al numero de WhatsApp de la empresa</li>
        <li>Alia (Claude AI) responde con vacantes disponibles</li>
        <li>Si hay interes, el agente solicita el CV en PDF/Word</li>
        <li>El CV se descarga, se extrae el texto y se estructuran los datos</li>
        <li>RH revisa candidatos en el panel admin y pre-selecciona</li>
        <li>El reclutador agenda entrevista en Google Calendar</li>
        <li>El candidato recibe notificacion automatica por WhatsApp</li>
      </ol>
    </div>
  </div>
</body>
</html>
"""


# ─────────────────────────────────────────────
# Arranque directo
# ─────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host=settings.app_host,
        port=settings.app_port,
        reload=True,
        log_level="info",
    )
