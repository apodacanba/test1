# Agente Reclutador IA con WhatsApp — Guia Completa

## Arquitectura del sistema

```
Prospecto (WhatsApp)
        │
        ▼
  Twilio API ──webhook──► FastAPI (Python)
                                │
                    ┌───────────┼────────────┐
                    ▼           ▼            ▼
              Claude AI     SQLite DB   Google Calendar
              (Alia, RH)   (candidatos,  (entrevistas)
                           vacantes)
                    │
                    ▼
            Admin REST API
            (Panel de RH)
```

---

## Paso 1 — Requisitos previos

- Python 3.11 o superior
- Cuenta en [Anthropic Console](https://console.anthropic.com/) (API Key)
- Cuenta en [Twilio](https://www.twilio.com/) (gratuita sirve para pruebas)
- Cuenta en [Google Cloud Console](https://console.cloud.google.com/)
- [ngrok](https://ngrok.com/) para exponer el servidor localmente

---

## Paso 2 — Instalar y configurar

```bash
# Clonar/entrar al directorio
cd ai-recruiter-agent

# Ejecutar setup automatico
chmod +x setup.sh
./setup.sh
```

---

## Paso 3 — Configurar credenciales (.env)

Edita el archivo `.env`:

```env
# Claude AI
ANTHROPIC_API_KEY=sk-ant-xxxxx

# Twilio WhatsApp
TWILIO_ACCOUNT_SID=ACxxxxxxxx
TWILIO_AUTH_TOKEN=xxxxxxxxxx
TWILIO_WHATSAPP_NUMBER=whatsapp:+14155238886

# Empresa
COMPANY_NAME=Mi Empresa S.A.
COMPANY_DESCRIPTION=Empresa de tecnologia y servicios en Mexico
RECRUITER_NAME=Recursos Humanos

# Google Calendar
RECRUITER_CALENDAR_ID=reclutador@miempresa.com

# URL publica (ngrok en desarrollo)
PUBLIC_URL=https://abc123.ngrok.io
```

### Donde obtener cada credencial:

| Credencial | Donde obtenerla |
|---|---|
| `ANTHROPIC_API_KEY` | console.anthropic.com → API Keys |
| `TWILIO_ACCOUNT_SID` / `AUTH_TOKEN` | console.twilio.com → Account Info |
| `TWILIO_WHATSAPP_NUMBER` | Twilio Sandbox: +1 415 523 8886 |
| `RECRUITER_CALENDAR_ID` | Google Calendar → Configuracion → ID del calendario |

---

## Paso 4 — Configurar Google Calendar

1. Ve a [Google Cloud Console](https://console.cloud.google.com/)
2. Crea un proyecto nuevo
3. Habilita la API: `Google Calendar API`
4. Ve a **Credenciales → Crear credenciales → ID de cliente OAuth 2.0**
5. Tipo de aplicacion: **Aplicacion de escritorio**
6. Descarga el archivo JSON y guardalo como `credentials.json` en la carpeta del proyecto
7. La primera vez que se use Calendar, se abrira el navegador para autorizar
   (el token se guardara en `token.json`)

---

## Paso 5 — Configurar Twilio Sandbox de WhatsApp

1. Ve a [Twilio Console](https://console.twilio.com/)
2. Messaging → Try it out → Send a WhatsApp message
3. Sigue las instrucciones para unirte al sandbox (envia el codigo al numero)
4. En **Sandbox Settings** configura:
   - **When a message comes in**: `https://TU_URL_NGROK/webhook/whatsapp`
   - Metodo: `POST`

Para produccion, solicita un numero real de WhatsApp Business API en Twilio.

---

## Paso 6 — Iniciar el servidor

```bash
# Activar entorno virtual
source .venv/bin/activate

# Iniciar servidor
python main.py

# En otra terminal, exponer con ngrok
ngrok http 8000
```

El servidor estara disponible en:
- **Panel principal**: http://localhost:8000
- **Swagger UI**: http://localhost:8000/docs
- **Webhook WhatsApp**: http://localhost:8000/webhook/whatsapp

---

## Paso 7 — Probar el flujo completo

### Desde WhatsApp (prospecto):
1. Agrega el numero de Twilio Sandbox a tus contactos
2. Envia cualquier mensaje (ej: "Hola, busco trabajo")
3. Alia (el agente) responde con las vacantes disponibles
4. Pregunta sobre un puesto especifico
5. Di "me interesa" o "estoy interesado"
6. El agente solicita tu CV
7. Envia un archivo PDF o Word
8. Recibes confirmacion de recepcion

### Desde el panel admin (reclutador):

```bash
# Ver candidatos con CV recibido
curl http://localhost:8000/admin/candidates?status=cv_received

# Ver dashboard
curl http://localhost:8000/admin/dashboard

# Pre-seleccionar candidato (cambiar estatus)
curl -X POST http://localhost:8000/admin/update-status \
  -H "Content-Type: application/json" \
  -d '{"application_id": 1, "new_status": "preselected"}'

# Agendar entrevista (crea evento en Google Calendar + notifica por WhatsApp)
curl -X POST http://localhost:8000/admin/schedule-interview \
  -H "Content-Type: application/json" \
  -d '{
    "application_id": 1,
    "interview_datetime": "2024-04-15T10:00:00",
    "duration_minutes": 60,
    "recruiter_email": "reclutador@empresa.com"
  }'
```

---

## Estructura del proyecto

```
ai-recruiter-agent/
├── main.py                    # Punto de entrada FastAPI
├── config.py                  # Configuracion centralizada
├── requirements.txt           # Dependencias Python
├── setup.sh                   # Script de instalacion
├── .env.example               # Plantilla de variables de entorno
│
├── database/
│   ├── models.py              # Modelos SQLAlchemy (candidatos, vacantes, etc.)
│   ├── db.py                  # Conexion y sesiones BD
│   └── seed.py                # Datos de ejemplo (5 vacantes)
│
├── agents/
│   ├── recruiter_agent.py     # Agente Claude AI (logica conversacional)
│   └── cv_processor.py        # Extraccion y estructuracion de CVs
│
├── integrations/
│   ├── whatsapp.py            # Cliente Twilio WhatsApp
│   └── google_calendar.py     # Google Calendar API
│
├── routers/
│   ├── webhook.py             # Endpoint webhook WhatsApp
│   └── admin.py               # API REST para reclutadores
│
├── knowledge/
│   └── jobs_knowledge.py      # Base de conocimiento del agente (prompts)
│
└── uploads/                   # CVs descargados (generado automaticamente)
```

---

## Estatus del proceso de un candidato

| Estatus | Descripcion |
|---|---|
| `interested` | Mostro interes, pendiente de CV |
| `cv_received` | CV recibido, en revision |
| `cv_reviewed` | CV revisado por RH |
| `preselected` | Pre-seleccionado para entrevista |
| `interview_sched` | Entrevista agendada en Calendar |
| `interviewed` | Entrevista realizada |
| `offer_sent` | Oferta de trabajo enviada |
| `hired` | Contratado |
| `rejected` | No seleccionado |
| `on_hold` | En base de talentos activa |

---

## Personalizar las vacantes

Edita `database/seed.py` con tus propias vacantes y vuelve a ejecutar:

```bash
python database/seed.py
```

O usa la API REST para agregar vacantes en caliente:

```bash
curl -X POST http://localhost:8000/admin/jobs \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Gerente de Operaciones",
    "department": "Operaciones",
    "location": "CDMX",
    "salary_range": "$35,000 - $50,000 MXN",
    "requirements": ["5 anos de experiencia", "MBA deseable"],
    "benefits": ["Auto", "Seguro medico mayor", "Bono anual"]
  }'
```

---

## Para produccion

1. **WhatsApp Business API**: Solicitar numero real en Twilio o via Meta directamente
2. **Base de datos**: Migrar de SQLite a PostgreSQL (cambiar `DATABASE_URL`)
3. **Almacenamiento de CVs**: Usar AWS S3 o Google Cloud Storage
4. **Servidor**: Desplegar en Railway, Render, AWS EC2, o Google Cloud Run
5. **Seguridad**: Habilitar validacion de firma Twilio en `routers/webhook.py`
6. **HTTPS**: Obligatorio para Twilio webhooks en produccion
