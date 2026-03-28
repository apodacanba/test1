"""
Router del webhook de WhatsApp (Twilio).
Recibe los mensajes entrantes y los despacha al agente.
"""
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Header, Request, BackgroundTasks
from fastapi.responses import PlainTextResponse
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database.db import get_db
from database.models import Candidate
from agents.recruiter_agent import RecruiterAgent
from agents.cv_processor import CVProcessor
from integrations.whatsapp import WhatsAppSender, parse_whatsapp_payload

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/webhook", tags=["webhook"])

sender = WhatsAppSender()
cv_processor = CVProcessor()


@router.post("/whatsapp", response_class=PlainTextResponse)
async def whatsapp_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    """
    Endpoint que recibe los mensajes de WhatsApp via Twilio.
    URL a configurar en: https://console.twilio.com/
    -> Messaging -> Try it out -> Send a WhatsApp message -> Sandbox Settings
    -> When a message comes in: https://TU_DOMINIO/webhook/whatsapp
    """
    form = await request.form()
    data = dict(form)
    payload = parse_whatsapp_payload(data)

    logger.info(
        f"Webhook recibido: {payload['phone_clean']} | "
        f"body='{payload['body'][:60]}' | media={payload['media_url'] is not None}"
    )

    # Instanciar agente
    agent = RecruiterAgent(db)

    # ── Caso 1: Mensaje de texto ──────────────────────
    if not payload["media_url"]:
        response_text = await agent.handle_message(
            phone_number=payload["phone_clean"],
            message_text=payload["body"],
        )
        _send_reply(payload["from_number"], response_text, background_tasks)

    # ── Caso 2: Archivo adjunto (CV) ──────────────────
    else:
        cv_types = [
            "application/pdf",
            "application/msword",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ]

        if payload["media_type"] in cv_types:
            # Confirmacion inmediata
            _send_reply(
                payload["from_number"],
                "📥 Recibí tu CV, estoy procesándolo... un momento por favor.",
                background_tasks,
            )
            # Procesar CV en background
            background_tasks.add_task(
                _process_cv_background,
                payload["from_number"],
                payload["phone_clean"],
                payload["media_url"],
                payload["media_type"],
                db,
            )
        else:
            _send_reply(
                payload["from_number"],
                "Por favor envía tu CV en formato *PDF* o *Word* (.docx). 🙏",
                background_tasks,
            )

    # Twilio espera una respuesta 200 OK con cuerpo vacio o TwiML
    return ""


def _send_reply(to_number: str, text: str, background_tasks: BackgroundTasks):
    """Encola el envio del mensaje de respuesta en background"""
    background_tasks.add_task(_do_send, to_number, text)


async def _do_send(to_number: str, text: str):
    try:
        sender.send_text(to_number, text)
    except Exception as e:
        logger.error(f"Error enviando mensaje a {to_number}: {e}")


async def _process_cv_background(
    from_number: str,
    phone_clean: str,
    media_url: str,
    media_type: str,
    db: AsyncSession,
):
    """
    Tarea en background para procesar el CV:
    1. Descarga el archivo
    2. Extrae texto
    3. Estructura con IA
    4. Actualiza BD
    5. Envia confirmacion al candidato
    """
    from database.db import AsyncSessionLocal
    from sqlalchemy import select

    async with AsyncSessionLocal() as session:
        try:
            result = await session.execute(
                select(Candidate).where(Candidate.phone_number == phone_clean)
            )
            candidate = result.scalar_one_or_none()
            if not candidate:
                logger.error(f"Candidato no encontrado: {phone_clean}")
                return

            # Procesar CV
            cv_data = await cv_processor.process(
                media_url=media_url,
                media_type=media_type,
                phone_number=phone_clean,
                twilio_sid=settings.twilio_account_sid,
                twilio_token=settings.twilio_auth_token,
            )

            # Actualizar candidato via el agente
            agent = RecruiterAgent(session)
            confirmation_msg = await agent.handle_cv_uploaded(
                candidate=candidate,
                file_path=cv_data["file_path"],
                extracted_data=cv_data["extracted"],
            )

            # Enviar confirmacion
            sender.send_text(from_number, confirmation_msg)
            logger.info(f"CV procesado correctamente para {phone_clean}")

        except Exception as e:
            logger.error(f"Error procesando CV de {phone_clean}: {e}")
            try:
                sender.send_text(
                    from_number,
                    "Hubo un problema al procesar tu CV. "
                    "Por favor intentalo de nuevo o contacta directamente a RH. 🙏",
                )
            except Exception:
                pass
