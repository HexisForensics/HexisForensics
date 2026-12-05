"""
Doutrina da Imagem do Disco (Linux), exercitada sem /dev e sem root.

O extrator lê o dispositivo com `open(caminho, "rb")` e confere o total
contra o tamanho real. Apontando-o para um ARQUIVO comum (que `_tamanho_do_disco`
mede por `os.stat`, pois o nó `/sys/block` não existe), o laço inteiro — hash
na aquisição, erro distinto de fim, excesso fatal — roda em qualquer sistema,
inclusive no CI do Windows. É o espelho de `test_computador_conclusoes.py`
para o caminho Linux.
"""

import hashlib
import io
import sys
import tempfile
from pathlib import Path

RAIZ_PROJETO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ_PROJETO))

import core.computador.extractors.physical_image_linux as mod  # noqa: E402
from core.computador.extractors.physical_image_linux import ImagemDiscoExtractor  # noqa: E402

falhas = []


def checar(nome, condicao):
    print(("  OK   " if condicao else " FALHA ") + nome)
    if not condicao:
        falhas.append(nome)


def preparar(caminho_dev):
    extrator = ImagemDiscoExtractor()
    extrator.definir_unidade(str(caminho_dev))
    return extrator


# ---------------------------------------------------------------------------
print("\n[1] Aquisição íntegra: imagem fiel, hash na aquisição, tamanho confere")
# ---------------------------------------------------------------------------
with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp)
    dados = bytes((i * 7) % 256 for i in range(3 * 1024 * 1024 + 123))  # 3 MiB + resto
    dispositivo = base / "disco_falso.bin"
    dispositivo.write_bytes(dados)
    sha_esperado = hashlib.sha256(dados).hexdigest()

    saida = base / "aquisicao"
    saida.mkdir()
    resultado = preparar(dispositivo).executar(saida)

    imagem = saida / "physical" / "imagem_disco_disco_falso.bin.img"
    checar("aquisição é sucesso", resultado.sucesso)
    checar("a imagem foi criada", imagem.is_file())
    checar("a imagem é byte-a-byte fiel", imagem.read_bytes() == dados)
    checar("o SHA-256 do resultado bate com o dos dados", resultado.detalhes["sha256"] == sha_esperado)
    checar("e aparece na mensagem do laudo", sha_esperado in resultado.mensagem)
    checar("o tamanho gravado é exatamente o do disco", resultado.detalhes["bytes"] == len(dados))
    checar("sem ressalva quando tamanho confere", "copia_incompleta" not in resultado.detalhes)
    hash_avulso = imagem.with_name(imagem.name + ".sha256")
    checar("o .sha256 é gravado ao lado, em formato sha256sum",
           hash_avulso.is_file() and hash_avulso.read_text(encoding="utf-8").startswith(sha_esperado))

# ---------------------------------------------------------------------------
print("\n[2] Abertura que falha NUNCA vira imagem de 0 byte")
# ---------------------------------------------------------------------------
with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp)
    saida = base / "aquisicao"
    saida.mkdir()
    inexistente = base / "nao_existe" / "sdZ"
    resultado = preparar(inexistente).executar(saida)

    checar("dispositivo que não abre é FALHA", not resultado.sucesso)
    checar("declarada como acesso negado (ressalva reconhecida)",
           resultado.detalhes.get("acesso_negado"))
    checar("e não gerou imagem nenhuma",
           not (saida / "physical").exists() or not any((saida / "physical").iterdir()))

# ---------------------------------------------------------------------------
print("\n[3] Erro de leitura no meio é distinto de fim do disco")
# ---------------------------------------------------------------------------
# Um setor defeituoso / mídia retirada no meio: imagem truncada por erro
# JAMAIS pode sair como completa.
class LeituraQuebrada:
    def __init__(self, dados, falha_apos_blocos):
        self._buf = io.BytesIO(dados)
        self._lidos = 0
        self._falha = falha_apos_blocos

    def read(self, n=-1):
        self._lidos += 1
        if self._lidos > self._falha:
            raise OSError(5, "Input/output error")
        return self._buf.read(n)

    def close(self):
        pass


with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp)
    dados = bytes((i * 3) % 256 for i in range(4 * 1024 * 1024))  # 4 blocos
    dispositivo = base / "disco_defeito.bin"
    dispositivo.write_bytes(dados)
    saida = base / "aquisicao"
    saida.mkdir()

    aberturas = []
    real_open = mod.open if hasattr(mod, "open") else open

    def open_falso(caminho, modo="r", *args, **kwargs):
        if "r" in modo and "b" in modo:
            return LeituraQuebrada(dados, falha_apos_blocos=1)  # quebra no 2º bloco
        return real_open(caminho, modo, *args, **kwargs)

    mod.open = open_falso
    try:
        resultado = preparar(dispositivo).executar(saida)
    finally:
        mod.open = real_open

    imagem = saida / "physical" / "imagem_disco_disco_defeito.bin.img"
    checar("erro de leitura é FALHA, nunca imagem completa", not resultado.sucesso)
    checar("o resultado marca a imagem como incompleta", resultado.detalhes.get("incompleta"))
    checar("registra o código de erro do sistema", resultado.detalhes.get("erro_so") == 5)
    checar("ainda assim o hash do que foi lido é registrado", bool(resultado.detalhes.get("sha256")))
    checar("e a imagem truncada tem só o que foi lido antes do erro",
           imagem.is_file() and imagem.stat().st_size == 1024 * 1024)

# ---------------------------------------------------------------------------
print("\n[4] Excesso é sempre fatal; a conferência fala em DISCO, não volume")
# ---------------------------------------------------------------------------
conferir = ImagemDiscoExtractor()._conferir_tamanho

completa, motivo = conferir(0, 1000)
checar("zero byte é FALHA, nunca imagem", not completa)

completa, motivo = conferir(1001, 1000)
checar("imagem MAIOR que o disco é FALHA", not completa)
checar("porque byte a mais não pertence ao disco", "MAIOR" in motivo)
checar("a mensagem fala em disco (não em volume)", "disco" in motivo.lower() and "volume" not in motivo.lower())

completa, _ = conferir(500, 1000)
checar("metade do disco é FALHA", not completa)

completa, ressalva = conferir(995, 1000)
checar("dentro da margem de 99% é sucesso com ressalva", completa and bool(ressalva))

completa, ressalva = conferir(1000, 1000)
checar("tamanho exato é sucesso sem ressalva", completa and not ressalva)

# ---------------------------------------------------------------------------
print("\n[5] O tamanho de referência mede o dispositivo, sem root")
# ---------------------------------------------------------------------------
with tempfile.TemporaryDirectory() as tmp:
    arquivo = Path(tmp) / "qualquer.bin"
    arquivo.write_bytes(b"x" * 4096)
    tam = ImagemDiscoExtractor()._tamanho_do_disco(str(arquivo))
    checar("para um arquivo comum, cai no tamanho do arquivo", tam == 4096)
    checar("inexistente devolve None, não zero travestido",
           ImagemDiscoExtractor()._tamanho_do_disco(str(Path(tmp) / "nada")) is None)

# ---------------------------------------------------------------------------
print("\n[6] Registro, plataforma e privilégio")
# ---------------------------------------------------------------------------
from services.extraction_service import listar_extratores  # noqa: E402

ids = [e.id for e in listar_extratores("Computador")]
checar("o extrator está registrado em Computador", "computador_imagem_disco" in ids)
checar("exige root", ImagemDiscoExtractor.requer_privilegio_root is True)
checar("o rótulo de privilégio é 'requer root'", ImagemDiscoExtractor.rotulo_privilegio == "requer root")
checar("tem três limitações declaradas, todas verdadeiras no Linux",
       len(ImagemDiscoExtractor.limitacoes_conhecidas) == 3)
checar("a limitação não repete a mentira do Windows ('é só do volume')",
       all("do volume" not in lim for lim in ImagemDiscoExtractor.limitacoes_conhecidas))

print("\n" + ("TODOS OS TESTES PASSARAM" if not falhas else f"{len(falhas)} FALHA(S): {falhas}"))
sys.exit(1 if falhas else 0)
