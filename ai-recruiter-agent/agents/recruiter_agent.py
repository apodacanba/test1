"""
Agente Reclutador IA basado en Claude.
Maneja la logica de conversacion, interpretacion de intenciones
y generacion de respuestas contextuales para prospectos.
"""
import json
import logging
from typing import Optional

import anthropic
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from config import settings
from database.models import Candidate, JobPosition, Application, ApplicationStatus, JobStatus
from knowledge.jobs_knowledge import get_agent_system_prompt, QUICK_RESPONSES

logger = logging.getLogger(__name__)

client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)

# Etapas de la conversacion
STAGE_GREETING    = "greeting"
STAGE_PRESENTING  = "presenting_jobs"
STAGE_ANSWERING   = "answering_questions"
STAGE_INTERESTED  = "interested"
STAGE_WAITING_CV  = "waiting_cv"
STAGE_CV_RECEIVED = "cv_received"
STAGE_FOLLOW_UP   = "follow_up"


class RecruiterAgent:
    """
    Agente de reclutamiento que usa Claude para conversar con prospectos.
    Mantiene el contexto de la conversacion en la BD.
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    # ─────────────────────────────────────────────
    # Punto de entrada principal
    # ─────────────────────────────────────────────

    async def handle_message(
        self,
        phone_number: str,
        message_text: str,
        media_url: Optional[str] = None,
        media_type: Optional[str] = None,
    ) -> str:
        """
        Procesa un mensaje entrante de WhatsApp y devuelve la respuesta del agente.
        """
        # 1. Obtener o crear candidato
        candidate = await self._get_or_create_candidate(phone_number)

        # 2. Detectar si es un CV adjunto
        if media_url and self._is_cv_media(media_type or ""):
            return await self._handle_cv_received(candidate, media_url, media_type)

        # 3. Agregar mensaje del usuario al historial
        history = candidate.conversation_history or []
        history.append({"role": "user", "content": message_text})

        # 4. Obtener vacantes abiertas
        open_jobs = await self._get_open_jobs()

        # 5. Obtener aplicaciones actuales del candidato
        applications = await self._get_candidate_applications(candidate.id)

        # 6. Construir contexto adicional
        context = self._build_context(candidate, applications)

        # 7. Llamar a Claude
        system_prompt = get_agent_system_prompt(open_jobs)
        if context:
            system_prompt += f"\n\n## CONTEXTO DEL CANDIDATO ACTUAL\n{context}"

        response_text = await self._call_claude(system_prompt, history)

        # 8. Actualizar historial y detectar cambio de etapa
        history.append({"role": "assistant", "content": response_text})

        # Limitar historial a ultimas 30 interacciones para no sobrecargar el prompt
        if len(history) > 30:
            history = history[-30:]

        new_stage = self._detect_stage(message_text, response_text, candidate.conversation_stage)

        # Actualizar candidato
        candidate.conversation_history = history
        candidate.conversation_stage = new_stage
        if new_stage == STAGE_WAITING_CV:
            await self._ensure_interest_application(candidate, open_jobs)

        await self.db.commit()
        return response_text

    # ─────────────────────────────────────────────
    # Manejo de CV recibido
    # ─────────────────────────────────────────────

    async def handle_cv_uploaded(
        self, candidate: Candidate, file_path: str, extracted_data: dict
    ) -> str:
        """
        Llamado desde el webhook despues de que el CV fue procesado.
        Actualiza el candidato y sus aplicaciones.
        """
        candidate.cv_file_path = file_path
        candidate.cv_extracted = extracted_data
        candidate.conversation_stage = STAGE_CV_RECEIVED

        # Actualizar datos del candidato con info del CV
        if extracted_data.get("name") and not candidate.name:
            candidate.name = extracted_data["name"]
        if extracted_data.get("email") and not candidate.email:
            candidate.email = extracted_data["email"]
        if extracted_data.get("skills"):
            candidate.skills = extracted_data["skills"]
        if extracted_data.get("years_experience"):
            candidate.years_experience = extracted_data["years_experience"]
        if extracted_data.get("education_level"):
            candidate.education_level = extracted_data["education_level"]

        # Actualizar estatus de aplicaciones
        apps = await self._get_candidate_applications(candidate.id)
        for app in apps:
            if app.status == ApplicationStatus.INTERESTED:
                app.status = ApplicationStatus.CV_RECEIVED

        await self.db.commit()

        name = candidate.name or "candidato/a"
        return (
            f"¡Muchas gracias, {name}! ✅ Hemos recibido tu CV correctamente.\n\n"
            f"Nuestro equipo de Recursos Humanos lo revisará en los próximos *3-5 días hábiles* "
            f"y te notificaremos el resultado por este mismo medio.\n\n"
            f"Si tienes alguna pregunta mientras tanto, con gusto te ayudo. 😊"
        )

    # ─────────────────────────────────────────────
    # Consulta de estatus
    # ─────────────────────────────────────────────

    async def get_status_message(self, candidate: Candidate) -> str:
        """Genera mensaje de estatus del proceso del candidato"""
        apps = await self._get_candidate_applications(candidate.id)
        if not apps:
            return (
                "No encontré ningún proceso activo a tu nombre. "
                "¿Te gustaría conocer nuestras vacantes disponibles? 📋"
            )

        lines = ["📊 *Tu estatus actual en nuestro proceso de selección:*\n"]
        for app in apps:
            status_label = self._status_label(app.status)
            lines.append(f"• *{app.job.title}*: {status_label}")
            if app.interview_datetime:
                lines.append(
                    f"  📅 Entrevista: {app.interview_datetime.strftime('%d/%m/%Y %H:%M')}"
                )
            if app.interview_meet_link:
                lines.append(f"  🔗 Link: {app.interview_meet_link}")

        lines.append("\n¿Tienes alguna pregunta? 😊")
        return "\n".join(lines)

    # ─────────────────────────────────────────────
    # Metodos privados auxiliares
    # ─────────────────────────────────────────────

    async def _get_or_create_candidate(self, phone_number: str) -> Candidate:
        result = await self.db.execute(
            select(Candidate).where(Candidate.phone_number == phone_number)
        )
        candidate = result.scalar_one_or_none()
        if not candidate:
            candidate = Candidate(phone_number=phone_number)
            self.db.add(candidate)
            await self.db.commit()
            await self.db.refresh(candidate)
        return candidate

    async def _get_open_jobs(self) -> list[dict]:
        result = await self.db.execute(
            select(JobPosition).where(JobPosition.status == JobStatus.OPEN)
        )
        jobs = result.scalars().all()
        return [
            {
                "id": j.id,
                "title": j.title,
                "department": j.department,
                "location": j.location,
                "salary_range": j.salary_range,
                "contract_type": j.contract_type,
                "description": j.description,
                "requirements": j.requirements,
                "nice_to_have": j.nice_to_have,
                "benefits": j.benefits,
                "skills_required": j.skills_required,
                "openings": j.openings,
            }
            for j in jobs
        ]

    async def _get_candidate_applications(self, candidate_id: int) -> list[Application]:
        result = await self.db.execute(
            select(Application)
            .where(Application.candidate_id == candidate_id)
            .join(Application.job)
        )
        return result.scalars().all()

    async def _ensure_interest_application(
        self, candidate: Candidate, open_jobs: list[dict]
    ):
        """Crea una aplicacion en estado INTERESTED si no existe ninguna"""
        apps = await self._get_candidate_applications(candidate.id)
        if not apps and open_jobs:
            # Aplicar al primer puesto por defecto; el reclutador ajusta
            first_job_id = open_jobs[0]["id"]
            app = Application(
                candidate_id=candidate.id,
                job_id=first_job_id,
                status=ApplicationStatus.INTERESTED,
            )
            self.db.add(app)

    async def _call_claude(
        self, system_prompt: str, history: list[dict]
    ) -> str:
        try:
            response = await client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=500,
                system=system_prompt,
                messages=history,
            )
            return response.content[0].text
        except Exception as e:
            logger.error(f"Error llamando a Claude: {e}")
            return (
                "Disculpa, tuve un problema técnico. "
                "Por favor intenta de nuevo en un momento. 🙏"
            )

    def _build_context(
        self, candidate: Candidate, applications: list[Application]
    ) -> str:
        parts = []
        if candidate.name:
            parts.append(f"Nombre del candidato: {candidate.name}")
        if candidate.email:
            parts.append(f"Email: {candidate.email}")
        if candidate.skills:
            parts.append(f"Habilidades: {', '.join(candidate.skills)}")
        if applications:
            for app in applications:
                parts.append(
                    f"Aplicacion: {app.job.title} — Estatus: {app.status.value}"
                )
        if candidate.cv_file_path:
            parts.append("CV recibido: Si")
        return "\n".join(parts)

    def _detect_stage(
        self, user_msg: str, assistant_msg: str, current_stage: str
    ) -> str:
        msg_lower = user_msg.lower()

        # Detectar si ya envio el CV -> lo maneja _handle_cv_received
        if current_stage == STAGE_CV_RECEIVED:
            return STAGE_FOLLOW_UP

        # Detectar interes
        interest_keywords = [
            "me interesa", "estoy interesado", "estoy interesada",
            "quiero aplicar", "si me interesa", "si, me interesa",
            "si quiero", "me gustaria aplicar", "como aplico",
        ]
        if any(kw in msg_lower for kw in interest_keywords):
            return STAGE_WAITING_CV

        # Detectar solicitud de estatus
        status_keywords = ["estatus", "estado", "como voy", "saber de mi proceso", "novedad"]
        if any(kw in msg_lower for kw in status_keywords):
            return STAGE_FOLLOW_UP

        # Detectar preguntas sobre vacantes
        if any(w in msg_lower for w in ["vacante", "puesto", "trabajo", "empleo", "plaza"]):
            return STAGE_ANSWERING

        return current_stage or STAGE_GREETING

    def _is_cv_media(self, media_type: str) -> bool:
        cv_types = [
            "application/pdf",
            "application/msword",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ]
        return media_type in cv_types

    async def _handle_cv_received(
        self, candidate: Candidate, media_url: str, media_type: str
    ) -> str:
        """Mensaje inmediato cuando se detecta un archivo adjunto"""
        candidate.conversation_stage = STAGE_CV_RECEIVED
        await self.db.commit()
        return (
            "¡Recibí un archivo! ⏳ Estoy procesando tu CV, dame un momento..."
        )

    def _status_label(self, status: ApplicationStatus) -> str:
        labels = {
            ApplicationStatus.INTERESTED:      "Interes registrado — esperando CV",
            ApplicationStatus.CV_RECEIVED:     "CV recibido — en revision",
            ApplicationStatus.CV_REVIEWED:     "CV revisado por RH",
            ApplicationStatus.PRESELECTED:     "✅ Pre-seleccionado/a",
            ApplicationStatus.INTERVIEW_SCHED: "📅 Entrevista agendada",
            ApplicationStatus.INTERVIEWED:     "Entrevistado/a — en decision",
            ApplicationStatus.OFFER_SENT:      "🎉 Oferta enviada",
            ApplicationStatus.HIRED:           "🏆 Contratado/a",
            ApplicationStatus.REJECTED:        "No seleccionado/a en esta ocasion",
            ApplicationStatus.ON_HOLD:         "En base de talentos activa",
        }
        return labels.get(status, status.value)
