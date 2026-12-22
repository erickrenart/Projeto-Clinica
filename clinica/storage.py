"""Armazenamento de arquivos. Hoje: disco local.
Na nuvem: crie outra classe com os mesmos métodos (S3, GCS, Azure...) e troque `armazenamento`.
No banco guardamos apenas o caminho RELATIVO (chave), nunca o caminho absoluto."""
import shutil
import uuid
from pathlib import Path

from .config import EXTENSOES_PERMITIDAS, UPLOADS_DIR
from .utils import ErroNegocio


class ArmazenamentoLocal:
    def salvar(self, origem, pasta, nome_base):
        ext = Path(origem).suffix.lower()
        if ext not in EXTENSOES_PERMITIDAS:
            raise ErroNegocio(f"Tipo de arquivo não permitido ({ext}). Use: {', '.join(sorted(EXTENSOES_PERMITIDAS))}")
        chave = f"{pasta}/{nome_base}_{uuid.uuid4().hex[:8]}{ext}"
        destino = UPLOADS_DIR / chave
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(origem, destino)
        return chave

    def caminho(self, chave):
        return UPLOADS_DIR / chave

    def remover(self, chave):
        if chave:
            self.caminho(chave).unlink(missing_ok=True)


armazenamento = ArmazenamentoLocal()
