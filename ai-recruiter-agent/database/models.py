"""
Modelos de base de datos para el Agente Reclutador IA
"""
from datetime import datetime
from enum import Enum as PyEnum

from sqlalchemy import (
    Column, String, Integer, Text, DateTime, Enum,
    ForeignKey, Boolean, JSON
)
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


# ─────────────────────────────────────────────
# Enumeraciones de estado
# ─────────────────────────────────────────────

class ApplicationStatus(str, PyEnum):
    """Estatus del proceso del candidato"""
    INTERESTED      = "interested"        # Mostro interes
    CV_RECEIVED     = "cv_received"       # CV recibido
    CV_REVIEWED     = "cv_reviewed"       # CV revisado por RH
    PRESELECTED     = "preselected"       # Pre-seleccionado
    INTERVIEW_SCHED = "interview_sched"   # Entrevista agendada
    INTERVIEWED     = "interviewed"       # Entrevistado
    OFFER_SENT      = "offer_sent"        # Oferta enviada
    HIRED           = "hired"             # Contratado
    REJECTED        = "rejected"          # No seleccionado
    ON_HOLD         = "on_hold"           # En espera


class JobStatus(str, PyEnum):
    """Estatus de la vacante"""
    OPEN     = "open"
    PAUSED   = "paused"
    CLOSED   = "closed"


# ─────────────────────────────────────────────
# Modelos
# ─────────────────────────────────────────────

class JobPosition(Base):
    """Vacantes disponibles"""
    __tablename__ = "job_positions"

    id              = Column(Integer, primary_key=True, autoincrement=True)
    title           = Column(String(200), nullable=False)
    department      = Column(String(100))
    location        = Column(String(150))        # Ciudad / Remoto / Hibrido
    salary_range    = Column(String(100))        # Ej: "$15,000 - $25,000 MXN"
    contract_type   = Column(String(80))         # Tiempo completo / Proyecto
    description     = Column(Text)
    requirements    = Column(JSON)               # Lista de requisitos
    nice_to_have    = Column(JSON)               # Habilidades deseables
    benefits        = Column(JSON)               # Beneficios
    skills_required = Column(JSON)               # Habilidades tecnicas
    status          = Column(Enum(JobStatus), default=JobStatus.OPEN)
    openings        = Column(Integer, default=1) # Numero de plazas
    created_at      = Column(DateTime, default=datetime.utcnow)
    updated_at      = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    applications    = relationship("Application", back_populates="job")


class Candidate(Base):
    """Candidatos / Prospectos"""
    __tablename__ = "candidates"

    id              = Column(Integer, primary_key=True, autoincrement=True)
    phone_number    = Column(String(30), unique=True, nullable=False, index=True)
    name            = Column(String(200))
    email           = Column(String(200))
    location        = Column(String(150))

    # Datos del CV extraidos por IA
    cv_file_path    = Column(String(500))
    cv_raw_text     = Column(Text)
    cv_extracted    = Column(JSON)               # Datos estructurados del CV

    # Habilidades y experiencia
    skills          = Column(JSON)               # Lista de habilidades
    years_experience= Column(Integer)
    education_level = Column(String(100))        # Licenciatura, Maestria, etc.
    current_job     = Column(String(200))
    expected_salary = Column(String(100))

    # Metadata de conversacion
    conversation_history = Column(JSON, default=list)
    conversation_stage   = Column(String(50), default="greeting")

    created_at      = Column(DateTime, default=datetime.utcnow)
    updated_at      = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    applications    = relationship("Application", back_populates="candidate")


class Application(Base):
    """Proceso de candidato por vacante"""
    __tablename__ = "applications"

    id              = Column(Integer, primary_key=True, autoincrement=True)
    candidate_id    = Column(Integer, ForeignKey("candidates.id"), nullable=False)
    job_id          = Column(Integer, ForeignKey("job_positions.id"), nullable=False)

    status          = Column(
        Enum(ApplicationStatus),
        default=ApplicationStatus.INTERESTED
    )

    # Entrevista
    interview_datetime  = Column(DateTime, nullable=True)
    calendar_event_id   = Column(String(200), nullable=True)
    interview_meet_link = Column(String(500), nullable=True)
    interview_notes     = Column(Text, nullable=True)

    # Evaluacion
    score           = Column(Integer, nullable=True)  # 0-100
    recruiter_notes = Column(Text, nullable=True)
    ai_match_score  = Column(Integer, nullable=True)  # Match IA 0-100
    ai_match_reason = Column(Text, nullable=True)

    created_at      = Column(DateTime, default=datetime.utcnow)
    updated_at      = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    candidate       = relationship("Candidate", back_populates="applications")
    job             = relationship("JobPosition", back_populates="applications")


class StatusLog(Base):
    """Historial de cambios de estatus"""
    __tablename__ = "status_logs"

    id              = Column(Integer, primary_key=True, autoincrement=True)
    application_id  = Column(Integer, ForeignKey("applications.id"))
    previous_status = Column(String(50))
    new_status      = Column(String(50))
    changed_by      = Column(String(100), default="ai_agent")  # ai_agent | recruiter
    notes           = Column(Text)
    created_at      = Column(DateTime, default=datetime.utcnow)
