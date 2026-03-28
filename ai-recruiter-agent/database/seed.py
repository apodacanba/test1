"""
Script para poblar la base de datos con vacantes de ejemplo.
Ejecuta: python database/seed.py
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from sqlalchemy.orm import Session
from database.db import sync_engine
from database.models import Base, JobPosition, JobStatus


JOBS = [
    {
        "title": "Desarrollador Backend Python",
        "department": "Tecnologia",
        "location": "Remoto / CDMX",
        "salary_range": "$25,000 - $40,000 MXN",
        "contract_type": "Tiempo completo",
        "description": (
            "Buscamos un desarrollador backend con experiencia en Python "
            "para integrarse a nuestro equipo de producto. "
            "Trabajaras en APIs REST, microservicios y pipelines de datos."
        ),
        "requirements": [
            "3+ anos de experiencia con Python",
            "Experiencia con FastAPI o Django/Flask",
            "Manejo de bases de datos SQL (PostgreSQL) y NoSQL",
            "Conocimiento de Docker y CI/CD",
            "Ingles intermedio-avanzado",
        ],
        "nice_to_have": [
            "Experiencia con Kubernetes",
            "Conocimiento de AWS o GCP",
            "Contribuciones a proyectos open source",
        ],
        "benefits": [
            "Seguro de gastos medicos",
            "Vales de despensa $2,000/mes",
            "Home office permanente",
            "30 dias de vacaciones al ano",
            "Capacitacion y certificaciones pagadas",
        ],
        "skills_required": ["Python", "FastAPI", "PostgreSQL", "Docker", "REST APIs"],
        "openings": 2,
    },
    {
        "title": "Analista de Datos / Data Analyst",
        "department": "Datos e Inteligencia de Negocios",
        "location": "Monterrey / Hibrido",
        "salary_range": "$18,000 - $30,000 MXN",
        "contract_type": "Tiempo completo",
        "description": (
            "Analista de datos para transformar informacion en insights "
            "accionables. Trabajaras con dashboards, KPIs y modelos predictivos."
        ),
        "requirements": [
            "2+ anos de experiencia en analisis de datos",
            "Dominio de SQL avanzado",
            "Experiencia con Power BI o Tableau",
            "Manejo de Python o R para analisis",
            "Habilidades de comunicacion y storytelling con datos",
        ],
        "nice_to_have": [
            "Experiencia con BigQuery o Snowflake",
            "Conocimiento de machine learning basico",
        ],
        "benefits": [
            "Seguro de gastos medicos mayor",
            "Fondo de ahorro",
            "2 dias home office",
            "Bonos por desempeno",
        ],
        "skills_required": ["SQL", "Python", "Power BI", "Tableau", "Excel avanzado"],
        "openings": 1,
    },
    {
        "title": "Ejecutivo de Ventas Corporativas",
        "department": "Ventas",
        "location": "CDMX / Guadalajara",
        "salary_range": "$15,000 - $20,000 MXN + comisiones sin tope",
        "contract_type": "Tiempo completo",
        "description": (
            "Ejecutivo de ventas B2B para vender soluciones tecnologicas "
            "a empresas medianas y grandes. Prospectacion, demos y cierre."
        ),
        "requirements": [
            "2+ anos en ventas B2B / corporativas",
            "Experiencia vendiendo software o tecnologia",
            "Cartera de clientes (deseable)",
            "Habilidades de negociacion y cierre",
            "Manejo de CRM (Salesforce, HubSpot)",
        ],
        "nice_to_have": [
            "Conocimiento del sector fintech o SaaS",
            "Ingles conversacional",
        ],
        "benefits": [
            "Comisiones sin tope",
            "Auto de empresa",
            "Telefono y plan de datos",
            "Seguro de vida",
            "Plan de carrera definido",
        ],
        "skills_required": ["Ventas B2B", "CRM", "Negociacion", "Prospectacion"],
        "openings": 3,
    },
    {
        "title": "Disenador UX/UI",
        "department": "Diseno de Producto",
        "location": "Remoto",
        "salary_range": "$20,000 - $35,000 MXN",
        "contract_type": "Tiempo completo",
        "description": (
            "Disenador UX/UI para crear experiencias digitales intuitivas "
            "y atractivas en productos web y moviles."
        ),
        "requirements": [
            "3+ anos de experiencia en UX/UI",
            "Dominio de Figma",
            "Portfolio con proyectos reales",
            "Experiencia en Design Systems",
            "Conocimiento de principios de accesibilidad",
        ],
        "nice_to_have": [
            "Conocimientos basicos de HTML/CSS",
            "Experiencia con motion design",
        ],
        "benefits": [
            "Home office 100%",
            "Presupuesto para equipamiento",
            "Cursos y conferencias pagadas",
            "Horario flexible",
        ],
        "skills_required": ["Figma", "UX Research", "Prototipado", "Design Systems"],
        "openings": 1,
    },
    {
        "title": "Soporte Tecnico N2",
        "department": "Customer Success",
        "location": "Guadalajara",
        "salary_range": "$12,000 - $16,000 MXN",
        "contract_type": "Tiempo completo",
        "description": (
            "Tecnico de soporte nivel 2 para resolver incidencias complejas, "
            "escalar problemas criticos y documentar soluciones."
        ),
        "requirements": [
            "1+ ano en soporte tecnico",
            "Conocimiento de redes (TCP/IP, DNS, VPN)",
            "Experiencia con sistemas Windows y Linux",
            "Habilidades de diagnostico y resolucion de problemas",
            "Atencion al cliente",
        ],
        "nice_to_have": [
            "Certificacion CompTIA A+ o ITIL",
            "Ingles tecnico",
        ],
        "benefits": [
            "Seguro de gastos medicos",
            "Caja de ahorro",
            "Capacitacion continua",
        ],
        "skills_required": ["Windows", "Linux", "Redes", "Ticketing", "SQL basico"],
        "openings": 2,
    },
]


def seed():
    Base.metadata.create_all(sync_engine)
    with Session(sync_engine) as session:
        existing = session.query(JobPosition).count()
        if existing:
            print(f"Ya existen {existing} vacantes en la BD. Omitiendo seed.")
            return

        for job_data in JOBS:
            job = JobPosition(**job_data, status=JobStatus.OPEN)
            session.add(job)

        session.commit()
        print(f"Se crearon {len(JOBS)} vacantes de ejemplo correctamente.")


if __name__ == "__main__":
    seed()
