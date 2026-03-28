"""
API REST de administracion para el reclutador humano.
Permite consultar candidatos, gestionar vacantes y agendar entrevistas.
"""
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from database.db import get_db
from database.models import (
    Application, ApplicationStatus, Candidate,
    JobPosition, JobStatus, StatusLog,
)
from integrations.google_calendar import GoogleCalendarService
from integrations.whatsapp import WhatsAppSender

router = APIRouter(prefix="/admin", tags=["admin"])
calendar_svc = GoogleCalendarService()
wa_sender = WhatsAppSender()


# ─────────────────────────────────────────────
# Schemas Pydantic
# ─────────────────────────────────────────────

class ScheduleInterviewRequest(BaseModel):
    application_id: int
    interview_datetime: datetime  # ISO format: "2024-03-15T10:00:00"
    duration_minutes: int = 60
    recruiter_email: Optional[str] = None
    notes: Optional[str] = None


class UpdateStatusRequest(BaseModel):
    application_id: int
    new_status: ApplicationStatus
    notes: Optional[str] = None


class CreateJobRequest(BaseModel):
    title: str
    department: Optional[str] = None
    location: Optional[str] = None
    salary_range: Optional[str] = None
    contract_type: Optional[str] = "Tiempo completo"
    description: Optional[str] = None
    requirements: Optional[list[str]] = None
    nice_to_have: Optional[list[str]] = None
    benefits: Optional[list[str]] = None
    skills_required: Optional[list[str]] = None
    openings: int = 1


# ─────────────────────────────────────────────
# Candidatos
# ─────────────────────────────────────────────

@router.get("/candidates")
async def list_candidates(
    status: Optional[str] = Query(None, description="Filtrar por estatus de aplicacion"),
    db: AsyncSession = Depends(get_db),
):
    """Lista todos los candidatos con sus aplicaciones"""
    query = select(Candidate).order_by(Candidate.created_at.desc())
    result = await db.execute(query)
    candidates = result.scalars().all()

    output = []
    for c in candidates:
        apps_result = await db.execute(
            select(Application).where(Application.candidate_id == c.id).join(Application.job)
        )
        apps = apps_result.scalars().all()

        if status and not any(a.status.value == status for a in apps):
            continue

        output.append({
            "id": c.id,
            "phone": c.phone_number,
            "name": c.name,
            "email": c.email,
            "skills": c.skills,
            "years_experience": c.years_experience,
            "cv_received": bool(c.cv_file_path),
            "stage": c.conversation_stage,
            "applications": [
                {
                    "id": a.id,
                    "job": a.job.title,
                    "status": a.status.value,
                    "ai_match_score": a.ai_match_score,
                    "interview_datetime": a.interview_datetime.isoformat() if a.interview_datetime else None,
                    "meet_link": a.interview_meet_link,
                }
                for a in apps
            ],
            "created_at": c.created_at.isoformat(),
        })

    return {"total": len(output), "candidates": output}


@router.get("/candidates/{candidate_id}/cv")
async def get_candidate_cv(candidate_id: int, db: AsyncSession = Depends(get_db)):
    """Retorna los datos extraidos del CV del candidato"""
    result = await db.execute(select(Candidate).where(Candidate.id == candidate_id))
    candidate = result.scalar_one_or_none()
    if not candidate:
        raise HTTPException(404, "Candidato no encontrado")

    return {
        "candidate_id": candidate_id,
        "name": candidate.name,
        "phone": candidate.phone_number,
        "cv_file": candidate.cv_file_path,
        "cv_extracted": candidate.cv_extracted,
        "raw_text_preview": (candidate.cv_raw_text or "")[:500],
    }


# ─────────────────────────────────────────────
# Agendar entrevista
# ─────────────────────────────────────────────

@router.post("/schedule-interview")
async def schedule_interview(
    req: ScheduleInterviewRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Agenda una entrevista en Google Calendar y notifica al candidato por WhatsApp.
    """
    # Buscar aplicacion
    result = await db.execute(
        select(Application).where(Application.id == req.application_id).join(Application.job)
    )
    app = result.scalar_one_or_none()
    if not app:
        raise HTTPException(404, "Aplicacion no encontrada")

    result_c = await db.execute(
        select(Candidate).where(Candidate.id == app.candidate_id)
    )
    candidate = result_c.scalar_one_or_none()

    # Crear evento en Google Calendar
    event = calendar_svc.create_interview_event(
        candidate_name=candidate.name or candidate.phone_number,
        candidate_phone=candidate.phone_number,
        job_title=app.job.title,
        start_datetime=req.interview_datetime,
        duration_minutes=req.duration_minutes,
        recruiter_email=req.recruiter_email,
        notes=req.notes,
    )

    # Actualizar aplicacion
    app.status = ApplicationStatus.INTERVIEW_SCHED
    app.interview_datetime = req.interview_datetime
    app.calendar_event_id = event["event_id"]
    app.interview_meet_link = event.get("meet_link")
    app.interview_notes = req.notes

    # Log de estatus
    log = StatusLog(
        application_id=app.id,
        previous_status=ApplicationStatus.PRESELECTED.value,
        new_status=ApplicationStatus.INTERVIEW_SCHED.value,
        changed_by="recruiter",
        notes=f"Entrevista agendada para {req.interview_datetime}",
    )
    db.add(log)
    await db.commit()

    # Notificar al candidato por WhatsApp
    fecha = req.interview_datetime.strftime("%A %d de %B de %Y a las %H:%M")
    msg = (
        f"¡Felicidades! 🎉 Has sido preseleccionado/a para el puesto de *{app.job.title}*.\n\n"
        f"📅 Tu entrevista está agendada para:\n*{fecha}* (Hora CDMX)\n\n"
    )
    if event.get("meet_link"):
        msg += f"🔗 Link de Google Meet:\n{event['meet_link']}\n\n"
    msg += "Por favor confirma tu asistencia respondiendo a este mensaje. ¡Mucho éxito! 💪"

    try:
        wa_sender.send_text(f"whatsapp:{candidate.phone_number}", msg)
    except Exception as e:
        pass  # No fallar si WhatsApp falla

    return {
        "success": True,
        "event_id": event["event_id"],
        "meet_link": event.get("meet_link"),
        "message": f"Entrevista agendada y candidato notificado via WhatsApp",
    }


# ─────────────────────────────────────────────
# Actualizar estatus manualmente
# ─────────────────────────────────────────────

@router.post("/update-status")
async def update_application_status(
    req: UpdateStatusRequest,
    db: AsyncSession = Depends(get_db),
):
    """Actualiza el estatus de una aplicacion manualmente"""
    result = await db.execute(
        select(Application).where(Application.id == req.application_id)
    )
    app = result.scalar_one_or_none()
    if not app:
        raise HTTPException(404, "Aplicacion no encontrada")

    old_status = app.status
    app.status = req.new_status

    log = StatusLog(
        application_id=app.id,
        previous_status=old_status.value,
        new_status=req.new_status.value,
        changed_by="recruiter",
        notes=req.notes,
    )
    db.add(log)
    await db.commit()

    # Notificar al candidato si cambio a un estatus relevante
    notif_statuses = {
        ApplicationStatus.PRESELECTED: "¡Buenas noticias! 🌟 Fuiste preseleccionado/a para continuar con tu proceso. Pronto te contactaremos para agendar una entrevista.",
        ApplicationStatus.REJECTED: "Gracias por tu interés en {company}. En esta ocasión continuaremos con otros perfiles, pero conservaremos tu información para futuras oportunidades. ¡Mucho éxito! 🍀",
        ApplicationStatus.HIRED: "¡Bienvenido/a al equipo! 🎊 Es un placer tenerte. Tu ejecutivo de RH se comunicará contigo para los siguientes pasos.",
        ApplicationStatus.OFFER_SENT: "¡Tenemos excelentes noticias! 🎉 Te enviamos una oferta formal de trabajo. Por favor revisa tu correo electrónico.",
    }

    if req.new_status in notif_statuses:
        result_c = await db.execute(
            select(Candidate).where(Candidate.id == app.candidate_id)
        )
        candidate = result_c.scalar_one_or_none()
        if candidate:
            msg = notif_statuses[req.new_status].format(company=settings.company_name)
            try:
                wa_sender.send_text(f"whatsapp:{candidate.phone_number}", msg)
            except Exception:
                pass

    return {"success": True, "old_status": old_status.value, "new_status": req.new_status.value}


# ─────────────────────────────────────────────
# Vacantes
# ─────────────────────────────────────────────

@router.get("/jobs")
async def list_jobs(db: AsyncSession = Depends(get_db)):
    """Lista todas las vacantes"""
    result = await db.execute(select(JobPosition).order_by(JobPosition.created_at.desc()))
    jobs = result.scalars().all()
    return {
        "total": len(jobs),
        "jobs": [
            {
                "id": j.id,
                "title": j.title,
                "department": j.department,
                "location": j.location,
                "status": j.status.value,
                "openings": j.openings,
                "created_at": j.created_at.isoformat(),
            }
            for j in jobs
        ],
    }


@router.post("/jobs")
async def create_job(req: CreateJobRequest, db: AsyncSession = Depends(get_db)):
    """Crea una nueva vacante"""
    job = JobPosition(**req.model_dump(), status=JobStatus.OPEN)
    db.add(job)
    await db.commit()
    await db.refresh(job)
    return {"success": True, "job_id": job.id}


@router.patch("/jobs/{job_id}/status")
async def update_job_status(
    job_id: int,
    status: JobStatus,
    db: AsyncSession = Depends(get_db),
):
    """Abre, pausa o cierra una vacante"""
    result = await db.execute(select(JobPosition).where(JobPosition.id == job_id))
    job = result.scalar_one_or_none()
    if not job:
        raise HTTPException(404, "Vacante no encontrada")
    job.status = status
    await db.commit()
    return {"success": True, "job_id": job_id, "status": status.value}


# ─────────────────────────────────────────────
# Dashboard de metricas basicas
# ─────────────────────────────────────────────

@router.get("/dashboard")
async def dashboard(db: AsyncSession = Depends(get_db)):
    """Metricas generales del proceso de reclutamiento"""
    from sqlalchemy import func

    total_candidates = (await db.execute(select(func.count(Candidate.id)))).scalar()
    total_jobs_open  = (await db.execute(
        select(func.count(JobPosition.id)).where(JobPosition.status == JobStatus.OPEN)
    )).scalar()

    apps_by_status = {}
    for status in ApplicationStatus:
        count = (await db.execute(
            select(func.count(Application.id)).where(Application.status == status)
        )).scalar()
        if count:
            apps_by_status[status.value] = count

    return {
        "total_candidates": total_candidates,
        "open_positions": total_jobs_open,
        "applications_by_status": apps_by_status,
    }
