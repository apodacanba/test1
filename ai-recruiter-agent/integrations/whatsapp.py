"""
Integracion con WhatsApp via Twilio.
Maneja el envio de mensajes y la validacion de webhooks.
"""
import hashlib
import hmac
import logging
from typing import Optional

from twilio.rest import Client as TwilioClient
from twilio.request_validator import RequestValidator

from config import settings

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# Cliente Twilio
# ─────────────────────────────────────────────

def get_twilio_client() -> TwilioClient:
    return TwilioClient(settings.twilio_account_sid, settings.twilio_auth_token)


# ─────────────────────────────────────────────
# Envio de mensajes
# ─────────────────────────────────────────────

class WhatsAppSender:
    """Envia mensajes de WhatsApp via Twilio"""

    def __init__(self):
        self.client = get_twilio_client()
        self.from_number = settings.twilio_whatsapp_number

    def send_text(self, to_number: str, body: str) -> str:
        """
        Envia un mensaje de texto.
        to_number debe estar en formato 'whatsapp:+521234567890'
        """
        if not to_number.startswith("whatsapp:"):
            to_number = f"whatsapp:{to_number}"

        try:
            message = self.client.messages.create(
                body=body,
                from_=self.from_number,
                to=to_number,
            )
            logger.info(f"Mensaje enviado a {to_number}: SID={message.sid}")
            return message.sid
        except Exception as e:
            logger.error(f"Error enviando mensaje a {to_number}: {e}")
            raise

    def send_with_media(self, to_number: str, body: str, media_url: str) -> str:
        """Envia mensaje con imagen o archivo adjunto"""
        if not to_number.startswith("whatsapp:"):
            to_number = f"whatsapp:{to_number}"

        try:
            message = self.client.messages.create(
                body=body,
                from_=self.from_number,
                to=to_number,
                media_url=[media_url],
            )
            return message.sid
        except Exception as e:
            logger.error(f"Error enviando media a {to_number}: {e}")
            raise


# ─────────────────────────────────────────────
# Validacion de firma Twilio
# ─────────────────────────────────────────────

def validate_twilio_signature(
    url: str,
    params: dict,
    signature: str,
) -> bool:
    """
    Valida que el webhook realmente viene de Twilio.
    En produccion SIEMPRE usar esto.
    """
    validator = RequestValidator(settings.twilio_auth_token)
    return validator.validate(url, params, signature)


# ─────────────────────────────────────────────
# Parser del payload de WhatsApp
# ─────────────────────────────────────────────

def parse_whatsapp_payload(form_data: dict) -> dict:
    """
    Extrae los campos relevantes del payload del webhook de Twilio.
    Retorna un dict normalizado.
    """
    # Numero de quien escribe (incluye el prefijo whatsapp:)
    from_number = form_data.get("From", "")
    # Quitar prefijo para almacenar en BD
    phone_clean = from_number.replace("whatsapp:", "").strip()

    num_media = int(form_data.get("NumMedia", 0))
    media_url  = form_data.get("MediaUrl0") if num_media > 0 else None
    media_type = form_data.get("MediaContentType0") if num_media > 0 else None

    return {
        "from_number":  from_number,          # whatsapp:+521234567890
        "phone_clean":  phone_clean,           # +521234567890
        "body":         form_data.get("Body", "").strip(),
        "message_sid":  form_data.get("MessageSid", ""),
        "num_media":    num_media,
        "media_url":    media_url,
        "media_type":   media_type,
        "profile_name": form_data.get("ProfileName", ""),
        "wa_id":        form_data.get("WaId", ""),
    }
