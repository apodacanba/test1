"""
Integracion con Google Calendar para agendar entrevistas.
Usa OAuth2 con credenciales de servicio o de usuario.
"""
import logging
from datetime import datetime, timedelta
from typing import Optional

from config import settings

logger = logging.getLogger(__name__)


class GoogleCalendarService:
    """
    Servicio para interactuar con Google Calendar.
    Permite crear, modificar y cancelar eventos de entrevistas.
    """

    def __init__(self):
        self._service = None

    def _get_service(self):
        """Inicializa el servicio de Google Calendar de forma lazy"""
        if self._service:
            return self._service

        try:
            from google.oauth2.credentials import Credentials
            from google_auth_oauthlib.flow import InstalledAppFlow
            from google.auth.transport.requests import Request
            from googleapiclient.discovery import build
            import os, pickle

            SCOPES = ["https://www.googleapis.com/auth/calendar"]
            creds = None

            token_file = settings.google_token_file
            if os.path.exists(token_file):
                with open(token_file, "rb") as token:
                    creds = pickle.load(token)

            if not creds or not creds.valid:
                if creds and creds.expired and creds.refresh_token:
                    creds.refresh(Request())
                else:
                    flow = InstalledAppFlow.from_client_secrets_file(
                        settings.google_credentials_file, SCOPES
                    )
                    creds = flow.run_local_server(port=0)
                with open(token_file, "wb") as token:
                    pickle.dump(creds, token)

            self._service = build("calendar", "v3", credentials=creds)
            return self._service

        except Exception as e:
            logger.error(f"Error inicializando Google Calendar: {e}")
            raise

    # ─────────────────────────────────────────────
    # Crear evento de entrevista
    # ─────────────────────────────────────────────

    def create_interview_event(
        self,
        candidate_name: str,
        candidate_phone: str,
        job_title: str,
        start_datetime: datetime,
        duration_minutes: int = 60,
        recruiter_email: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> dict:
        """
        Crea un evento en el calendario del reclutador.
        Devuelve el evento creado con su ID y link de Meet.
        """
        service = self._get_service()
        end_datetime = start_datetime + timedelta(minutes=duration_minutes)

        description = (
            f"Entrevista de trabajo\n"
            f"Candidato: {candidate_name}\n"
            f"Telefono: {candidate_phone}\n"
            f"Puesto: {job_title}\n"
        )
        if notes:
            description += f"\nNotas: {notes}"

        attendees = []
        if recruiter_email:
            attendees.append({"email": recruiter_email})

        event_body = {
            "summary": f"Entrevista — {candidate_name} | {job_title}",
            "description": description,
            "start": {
                "dateTime": start_datetime.isoformat(),
                "timeZone": "America/Mexico_City",
            },
            "end": {
                "dateTime": end_datetime.isoformat(),
                "timeZone": "America/Mexico_City",
            },
            "attendees": attendees,
            "conferenceData": {
                "createRequest": {
                    "requestId": f"interview-{candidate_phone}-{int(start_datetime.timestamp())}",
                    "conferenceSolutionKey": {"type": "hangoutsMeet"},
                }
            },
            "reminders": {
                "useDefault": False,
                "overrides": [
                    {"method": "email", "minutes": 60},
                    {"method": "popup", "minutes": 15},
                ],
            },
        }

        event = service.events().insert(
            calendarId=settings.recruiter_calendar_id or "primary",
            body=event_body,
            conferenceDataVersion=1,
            sendUpdates="all",
        ).execute()

        meet_link = None
        if event.get("conferenceData", {}).get("entryPoints"):
            for ep in event["conferenceData"]["entryPoints"]:
                if ep.get("entryPointType") == "video":
                    meet_link = ep.get("uri")
                    break

        logger.info(
            f"Evento creado: {event['id']} — "
            f"{candidate_name} | {job_title} | {start_datetime}"
        )

        return {
            "event_id": event["id"],
            "html_link": event.get("htmlLink"),
            "meet_link": meet_link,
            "start": start_datetime.isoformat(),
            "end": end_datetime.isoformat(),
        }

    # ─────────────────────────────────────────────
    # Consultar disponibilidad
    # ─────────────────────────────────────────────

    def get_free_slots(
        self,
        date: datetime,
        duration_minutes: int = 60,
        work_start_hour: int = 9,
        work_end_hour: int = 18,
    ) -> list[datetime]:
        """
        Devuelve los slots libres en el calendario del reclutador para un dia.
        """
        service = self._get_service()
        calendar_id = settings.recruiter_calendar_id or "primary"

        day_start = date.replace(hour=work_start_hour, minute=0, second=0, microsecond=0)
        day_end   = date.replace(hour=work_end_hour,   minute=0, second=0, microsecond=0)

        body = {
            "timeMin": day_start.isoformat() + "Z",
            "timeMax": day_end.isoformat() + "Z",
            "items": [{"id": calendar_id}],
        }
        freebusy = service.freebusy().query(body=body).execute()
        busy_times = freebusy.get("calendars", {}).get(calendar_id, {}).get("busy", [])

        # Generar slots cada `duration_minutes` y filtrar los ocupados
        free_slots = []
        slot = day_start
        while slot + timedelta(minutes=duration_minutes) <= day_end:
            slot_end = slot + timedelta(minutes=duration_minutes)
            if not self._is_busy(slot, slot_end, busy_times):
                free_slots.append(slot)
            slot += timedelta(minutes=duration_minutes)

        return free_slots

    def _is_busy(
        self, start: datetime, end: datetime, busy_times: list[dict]
    ) -> bool:
        for b in busy_times:
            b_start = datetime.fromisoformat(b["start"].replace("Z", "+00:00"))
            b_end   = datetime.fromisoformat(b["end"].replace("Z", "+00:00"))
            if start < b_end and end > b_start:
                return True
        return False

    # ─────────────────────────────────────────────
    # Cancelar / Eliminar evento
    # ─────────────────────────────────────────────

    def cancel_event(self, event_id: str) -> bool:
        try:
            service = self._get_service()
            service.events().delete(
                calendarId=settings.recruiter_calendar_id or "primary",
                eventId=event_id,
                sendUpdates="all",
            ).execute()
            return True
        except Exception as e:
            logger.error(f"Error cancelando evento {event_id}: {e}")
            return False
