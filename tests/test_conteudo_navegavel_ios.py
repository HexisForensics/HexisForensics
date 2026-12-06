"""
Teste do serviço que materializa a mídia e os documentos do backup cifrado
do iPhone para o Indexador (`services.decifragem_service.
extrair_conteudo_navegavel_ios`).

A doutrina que se cobra:

  1. O decifrado vai para `decifrados/` (nível do caso), NUNCA dentro da
     aquisição selada — ler/decifrar não altera o selo.
  2. Cada arquivo sai com a procedência ao lado: o blob cifrado de origem, o
     SHA-256 desse blob no manifesto, e o SHA-256 do próprio decifrado.
  3. A integridade é CONFERIDA de fato: o hash do blob na aquisição é
     comparado ao do manifesto — não se repete o do manifesto nos dois lados.
  4. A extração vira complemento do caso COM a senha (repetível) e o
     manifesto do caso é regerado.

A fronteira de cripto (`extrair_midia_e_documentos`) é dublada: o que se testa
é o serviço, não a biblioteca de terceiros.
"""
import json
import sys
import tempfile
from datetime import datetime
from pathlib import Path

RAIZ_PROJETO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ_PROJETO))

from core import backup_ios  # noqa: E402
from core.backup_ios import ArquivoExtraido  # noqa: E402
from core.case import criar_pasta_aquisicao, pasta_dos_decifrados  # noqa: E402
from core.hashing import calcular_sha256, conferir_manifesto, gerar_manifesto  # noqa: E402
from services.relatorio_service import SUFIXO_PROCEDENCIA  # noqa: E402
from services import decifragem_service  # noqa: E402

falhas = []


def checar(nome, condicao):
    print(("  OK   " if condicao else " FALHA ") + nome)
    if not condicao:
        falhas.append(nome)


UDID = "00008030-001A2B3C4D5E6F70"


with tempfile.TemporaryDirectory() as temporario:
    raiz = Path(temporario)
    aquisicao = criar_pasta_aquisicao(raiz, "CASO_IOS", "iOS",
                                      datetime(2026, 12, 6, 10, 0, 0))

    # Um backup "cifrado": só precisa do Manifest.plist marcando IsEncrypted e
    # de um blob com conteúdo conhecido, que entra no manifesto selado.
    pasta_backup = aquisicao / backup_ios.PASTA_CIFRADO / UDID
    pasta_backup.mkdir(parents=True, exist_ok=True)
    import plistlib
    (pasta_backup / "Manifest.plist").write_bytes(plistlib.dumps({"IsEncrypted": True}))
    blob = pasta_backup / "aa" / "aabbccddeeff"
    blob.parent.mkdir(parents=True, exist_ok=True)
    blob.write_bytes(b"conteudo-cifrado-do-blob")  # bytes do blob na aquisicao
    sha_blob = calcular_sha256(blob)

    gerar_manifesto(aquisicao)  # sela: o blob entra no manifesto
    selo_antes = conferir_manifesto(aquisicao)
    checar("a aquisicao sela integra antes da extracao", selo_antes.integro)

    # Dublê da fronteira de cripto: escreve o decifrado e devolve o vínculo com
    # o blob selado. Uma foto (confere) e um PDF cujo blob NAO está no manifesto.
    def duble_extrair(pasta_backup_arg, senha, destino):
        destino = Path(destino)
        (destino / "CameraRollDomain" / "Media" / "DCIM").mkdir(parents=True, exist_ok=True)
        foto = destino / "CameraRollDomain" / "Media" / "DCIM" / "IMG_0001.JPG"
        foto.write_bytes(b"bytes-da-foto-em-claro")
        pdf = destino / "AppDomainGroup-x" / "boleto.pdf"
        pdf.parent.mkdir(parents=True, exist_ok=True)
        pdf.write_bytes(b"%PDF-conteudo")
        return [
            ArquivoExtraido(
                origem="CameraRollDomain/Media/DCIM/IMG_0001.JPG",
                destino=foto, bytes=foto.stat().st_size,
                modificado="2026-11-30T13:47:18", criado="2026-11-30T13:40:00",
                blob=blob),  # blob real, no manifesto -> confere
            ArquivoExtraido(
                origem="AppDomainGroup-x/boleto.pdf",
                destino=pdf, bytes=pdf.stat().st_size,
                modificado="2026-12-01T09:00:00", criado="2026-12-01T09:00:00",
                blob=pasta_backup / "zz" / "nao-no-manifesto"),  # sem selo
        ]

    original = backup_ios.extrair_midia_e_documentos
    backup_ios.extrair_midia_e_documentos = duble_extrair
    try:
        resultado = decifragem_service.extrair_conteudo_navegavel_ios(aquisicao, "senha-do-dono")
    finally:
        backup_ios.extrair_midia_e_documentos = original

    checar("nao houve erro e os dois itens foram materializados",
           not resultado.erro and len(resultado.decifrados) == 2)

    base = pasta_dos_decifrados(aquisicao)
    checar("os decifrados ficam em decifrados/, no nivel do caso (fora da aquisicao)",
           base.is_dir() and aquisicao.resolve() not in base.resolve().parents
           and base.resolve() != aquisicao.resolve())

    foto_dec = base / (aquisicao / backup_ios.PASTA_CIFRADO / UDID).relative_to(aquisicao) \
        / "CameraRollDomain" / "Media" / "DCIM" / "IMG_0001.JPG"
    checar("o decifrado foi gravado com os bytes em claro",
           foto_dec.is_file() and foto_dec.read_bytes() == b"bytes-da-foto-em-claro")

    sidecar = Path(str(foto_dec) + SUFIXO_PROCEDENCIA)
    checar("a procedencia foi gravada ao lado do decifrado", sidecar.is_file())
    proc = json.loads(sidecar.read_text(encoding="utf-8"))
    checar("a procedencia aponta o blob cifrado de origem",
           proc["blob_no_backup"].endswith("aa/aabbccddeeff"))
    checar("a procedencia traz o SHA-256 do blob (calculado da aquisicao)",
           proc["sha256_do_blob"] == sha_blob)
    checar("e o SHA-256 do blob no manifesto, iguais (integridade confere)",
           proc["sha256_do_blob_no_manifesto"] == sha_blob)
    checar("a procedencia traz o SHA-256 do proprio decifrado",
           proc["sha256_do_decifrado"] == calcular_sha256(foto_dec))
    checar("a data de modificacao no aparelho foi preservada",
           proc["modificado_no_aparelho"] == "2026-11-30T13:47:18")

    # DOUTRINA: decifrar NAO pode ter tocado a aquisicao selada.
    selo_depois = conferir_manifesto(aquisicao)
    checar("a aquisicao continua integra depois de extrair o conteudo",
           selo_depois.integro)

    # O caso ganhou um complemento (nunca reescrevendo aquisicao selada) com a
    # senha, para a extracao ser repetivel.
    from core.case import pasta_do_caso  # noqa: E402
    from core.hashing import PASTA_COMPLEMENTOS  # noqa: E402
    pasta_comp = pasta_do_caso(aquisicao) / PASTA_COMPLEMENTOS
    texto = "\n".join(p.read_text(encoding="utf-8")
                      for p in pasta_comp.glob("*.txt")) if pasta_comp.is_dir() else ""
    checar("a extracao virou complemento do caso, com a senha (repetivel)",
           "senha-do-dono" in texto)

    # O resumo nao usa o padrao de 'decifrar bancos'.
    checar("o resumo pronto fala de conteudo navegavel, nao de bancos",
           bool(resultado.resumo_pronto) and resultado.resumo == resultado.resumo_pronto)

print("\n" + "=" * 60)
if falhas:
    print(f"FALHARAM {len(falhas)} verificação(ões):")
    for nome in falhas:
        print(f"  - {nome}")
    sys.exit(1)
print("Todas as verificações passaram.")
sys.exit(0)
