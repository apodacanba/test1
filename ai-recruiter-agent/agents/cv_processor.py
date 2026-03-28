"""
Procesador de CVs: descarga, extrae texto y usa Claude para
estructurar la informacion del candidato.
"""
import io
import json
import logging
import mimetypes
import os
import re
from pathlib import Path
from typing import Optional

import aiofiles
import httpx
import anthropic

from config import settings

logger = logging.getLogger(__name__)

client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)

# Tipos MIME aceptados como CV
CV_MIME_TYPES = {
    "application/pdf": ".pdf",
    "application/msword": ".doc",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
}


class CVProcessor:
    """
    Descarga el CV desde WhatsApp/Twilio, lo guarda localmente,
    extrae el texto y usa Claude para estructurar los datos.
    """

    def __init__(self, uploads_dir: str = settings.uploads_dir):
        self.uploads_dir = Path(uploads_dir)
        self.uploads_dir.mkdir(parents=True, exist_ok=True)

    # ─────────────────────────────────────────────
    # Punto de entrada principal
    # ─────────────────────────────────────────────

    async def process(
        self,
        media_url: str,
        media_type: str,
        phone_number: str,
        twilio_sid: str,
        twilio_token: str,
    ) -> dict:
        """
        Descarga y procesa el CV.
        Devuelve un dict con:
          - file_path: ruta local del archivo
          - raw_text: texto plano extraido
          - extracted: datos estructurados (nombre, email, skills, etc.)
        """
        # 1. Descargar archivo
        file_path = await self._download_file(
            media_url, media_type, phone_number, twilio_sid, twilio_token
        )

        # 2. Extraer texto segun tipo
        raw_text = self._extract_text(file_path, media_type)

        # 3. Usar Claude para estructurar la informacion
        extracted = await self._extract_with_ai(raw_text)

        return {
            "file_path": str(file_path),
            "raw_text": raw_text[:5000],  # Guardar solo 5k chars en BD
            "extracted": extracted,
        }

    # ─────────────────────────────────────────────
    # Descarga del archivo
    # ─────────────────────────────────────────────

    async def _download_file(
        self,
        url: str,
        media_type: str,
        phone_number: str,
        twilio_sid: str,
        twilio_token: str,
    ) -> Path:
        """Descarga el archivo de Twilio (requiere autenticacion basic)"""
        extension = CV_MIME_TYPES.get(media_type, ".pdf")
        safe_phone = re.sub(r"[^\d]", "", phone_number)
        filename = f"cv_{safe_phone}_{_timestamp()}{extension}"
        file_path = self.uploads_dir / filename

        async with httpx.AsyncClient() as client_http:
            response = await client_http.get(
                url,
                auth=(twilio_sid, twilio_token),
                follow_redirects=True,
                timeout=30.0,
            )
            response.raise_for_status()

        async with aiofiles.open(file_path, "wb") as f:
            await f.write(response.content)

        logger.info(f"CV descargado: {file_path}")
        return file_path

    # ─────────────────────────────────────────────
    # Extraccion de texto
    # ─────────────────────────────────────────────

    def _extract_text(self, file_path: Path, media_type: str) -> str:
        """Extrae texto plano segun el tipo de archivo"""
        try:
            if media_type == "application/pdf":
                return self._extract_pdf(file_path)
            elif media_type in (
                "application/msword",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            ):
                return self._extract_docx(file_path)
        except Exception as e:
            logger.error(f"Error extrayendo texto de {file_path}: {e}")
        return ""

    def _extract_pdf(self, file_path: Path) -> str:
        try:
            import PyPDF2
            text_parts = []
            with open(file_path, "rb") as f:
                reader = PyPDF2.PdfReader(f)
                for page in reader.pages:
                    text_parts.append(page.extract_text() or "")
            return "\n".join(text_parts)
        except ImportError:
            logger.warning("PyPDF2 no instalado, retornando texto vacio")
            return ""

    def _extract_docx(self, file_path: Path) -> str:
        try:
            import docx
            doc = docx.Document(str(file_path))
            return "\n".join(p.text for p in doc.paragraphs if p.text.strip())
        except ImportError:
            logger.warning("python-docx no instalado, retornando texto vacio")
            return ""

    # ─────────────────────────────────────────────
    # Estructuracion con IA
    # ─────────────────────────────────────────────

    async def _extract_with_ai(self, raw_text: str) -> dict:
        """
        Usa Claude para extraer informacion estructurada del CV.
        Devuelve un dict con los campos del candidato.
        """
        if not raw_text.strip():
            return {}

        prompt = f"""Analiza el siguiente CV y extrae la informacion en formato JSON estricto.
Devuelve UNICAMENTE el JSON, sin texto adicional, sin markdown, sin comentarios.

CV:
\"\"\"
{raw_text[:8000]}
\"\"\"

Estructura JSON requerida:
{{
  "name": "Nombre completo",
  "email": "correo@ejemplo.com",
  "phone": "numero de telefono si aparece",
  "location": "Ciudad, Estado, Pais",
  "current_job": "Puesto actual o mas reciente",
  "current_company": "Empresa actual o mas reciente",
  "years_experience": 5,
  "education_level": "Licenciatura|Maestria|Doctorado|Tecnico|Bachillerato|Otro",
  "education_detail": "Carrera - Universidad",
  "skills": ["skill1", "skill2", "skill3"],
  "languages": ["Español - Nativo", "Ingles - Avanzado"],
  "expected_salary": "monto si se menciona, sino null",
  "summary": "Resumen de 2-3 lineas del perfil del candidato"
}}

Si algun campo no esta disponible, usa null."""

        try:
            response = await client.messages.create(
                model="claude-haiku-4-5-20251001",  # Modelo rapido para extraccion
                max_tokens=1000,
                messages=[{"role": "user", "content": prompt}],
            )
            text = response.content[0].text.strip()

            # Limpiar posible markdown
            text = re.sub(r"^```json\s*", "", text)
            text = re.sub(r"\s*```$", "", text)

            return json.loads(text)
        except json.JSONDecodeError as e:
            logger.error(f"Error parseando JSON de Claude: {e}")
            return {}
        except Exception as e:
            logger.error(f"Error en extraccion IA: {e}")
            return {}


def _timestamp() -> str:
    from datetime import datetime
    return datetime.utcnow().strftime("%Y%m%d_%H%M%S")
