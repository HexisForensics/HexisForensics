"""
Testes da extração de mídia e documentos do backup do iPhone
(`core.backup_ios.extrair_midia_e_documentos`).

O que travam:

  1. Seleção por EXTENSÃO: fotos, vídeos e documentos entram; os metadados e
     miniaturas que moram junto da Câmera (.plist, .ithmb, .cloudphotodb) NÃO.
     Sem isso a galeria do Indexador viria cheia de lixo do sistema.
  2. O arquivo materializado tem os bytes do conteúdo decifrado e preserva o
     caminho de origem (domínio/relative_path) — a procedência.
  3. Cada item guarda o BLOB cifrado de onde saiu: é ele que está no manifesto
     selado, a ponte entre o decifrado e o selo.

Usa um backup DUBLÊ (sem cripto real): o que se testa é a regra de seleção e
gravação, não a biblioteca de terceiros.
"""
import sys
import tempfile
import types
from datetime import datetime
from pathlib import Path

RAIZ_PROJETO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ_PROJETO))

falhas = []


def checar(nome, condicao):
    print(("  OK   " if condicao else " FALHA ") + nome)
    if not condicao:
        falhas.append(nome)


class _EntradaDuble:
    def __init__(self, domain, relative_path, conteudo, blob):
        self.domain = domain
        self.relative_path = relative_path
        self._conteudo = conteudo
        self.real_path = blob
        self.last_modified = datetime(2026, 10, 31, 13, 47, 18)
        self.created = datetime(2026, 10, 31, 13, 40, 0)

    def is_file(self):
        return True

    def read_bytes(self):
        return self._conteudo


class _BackupDuble:
    def __init__(self, entradas):
        self._entradas = entradas

    @classmethod
    def from_path(cls, pasta, senha):
        return _ENTRADAS_ATUAIS

    def iter_files(self):
        return iter(self._entradas)


_ENTRADAS_ATUAIS = None


def _instalar_duble(entradas):
    """Faz `from pyiosbackup import Backup` devolver o dublê."""
    global _ENTRADAS_ATUAIS
    _ENTRADAS_ATUAIS = _BackupDuble(entradas)
    modulo = types.ModuleType("pyiosbackup")
    modulo.Backup = _BackupDuble
    sys.modules["pyiosbackup"] = modulo


# ---------------------------------------------------------------------------
print("\n[1] Seleciona midia e documentos por extensao; descarta metadados")
# ---------------------------------------------------------------------------
from core import backup_ios  # noqa: E402

entradas = [
    _EntradaDuble("CameraRollDomain", "Media/DCIM/100APPLE/IMG_0001.JPG", b"foto-jpg", "blobs/aa/img1"),
    _EntradaDuble("CameraRollDomain", "Media/DCIM/100APPLE/IMG_0002.HEIC", b"foto-heic", "blobs/bb/img2"),
    _EntradaDuble("CameraRollDomain", "Media/DCIM/100APPLE/IMG_0003.MOV", b"video-mov-xxxx", "blobs/cc/vid3"),
    _EntradaDuble("AppDomain-com.apple.DocumentsApp", "Documents/boleto.pdf", b"%PDF-fake", "blobs/dd/pdf4"),
    # Lixo que NAO pode entrar:
    _EntradaDuble("CameraRollDomain", "Media/PhotoData/Photos.sqlite", b"db", "blobs/ee/db5"),
    _EntradaDuble("CameraRollDomain", "Media/DCIM/100APPLE/IMG_0001.JPG.ithmb", b"thumb", "blobs/ff/t6"),
    _EntradaDuble("CameraRollDomain", "Media/PhotoData/AlbumsMetadata/x.albummetadata", b"meta", "blobs/gg/m7"),
    _EntradaDuble("HomeDomain", "Library/Preferences/com.apple.x.plist", b"plist", "blobs/hh/p8"),
]
_instalar_duble(entradas)

with tempfile.TemporaryDirectory() as td:
    destino = Path(td)
    extraidos = backup_ios.extrair_midia_e_documentos(Path("ignorado"), "senha", destino)
    nomes = sorted(Path(e.destino).name for e in extraidos)
    checar("extraiu exatamente 4 itens (3 midia + 1 doc)", len(extraidos) == 4)
    checar("pegou a foto JPG", "IMG_0001.JPG" in nomes)
    checar("pegou a foto HEIC", "IMG_0002.HEIC" in nomes)
    checar("pegou o video MOV", "IMG_0003.MOV" in nomes)
    checar("pegou o PDF", "boleto.pdf" in nomes)
    checar("NAO pegou o banco .sqlite", "Photos.sqlite" not in nomes)
    checar("NAO pegou a miniatura .ithmb", not any(n.endswith(".ithmb") for n in nomes))
    checar("NAO pegou .albummetadata", not any(n.endswith(".albummetadata") for n in nomes))
    checar("NAO pegou .plist", not any(n.endswith(".plist") for n in nomes))

    por_nome = {Path(e.destino).name: e for e in extraidos}
    pdf = por_nome["boleto.pdf"]
    checar("o arquivo foi gravado com os bytes do conteudo",
           pdf.destino.is_file() and pdf.destino.read_bytes() == b"%PDF-fake")
    checar("a procedencia (origem) traz dominio + caminho",
           pdf.origem == "AppDomain-com.apple.DocumentsApp/Documents/boleto.pdf")
    checar("o blob cifrado de origem foi guardado", pdf.blob == Path("blobs/dd/pdf4"))
    checar("preserva o caminho dominio/relative_path no destino",
           pdf.destino.as_posix().endswith(
               "AppDomain-com.apple.DocumentsApp/Documents/boleto.pdf"))
    jpg = por_nome["IMG_0001.JPG"]
    checar("a data de modificacao do backup foi lida", jpg.modificado.startswith("2026-10-31"))

# ---------------------------------------------------------------------------
print("\n" + "=" * 60)
if falhas:
    print(f"RESULTADO: {len(falhas)} FALHA(S): " + "; ".join(falhas))
    sys.exit(1)
print("RESULTADO: extracao de midia/documentos do iOS — todos os testes passaram.")
sys.exit(0)
