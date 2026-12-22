"""Configurações. Para a versão web/nuvem, basta trocar caminhos/conexões aqui."""
import os
from pathlib import Path

BASE_DIR = Path(os.environ.get("CLINICA_DATA", Path(__file__).resolve().parent.parent / "dados"))
DB_PATH = BASE_DIR / "clinica.db"
UPLOADS_DIR = BASE_DIR / "uploads"
EXTENSOES_PERMITIDAS = {".jpg", ".jpeg", ".png", ".webp", ".pdf"}
