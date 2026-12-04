#!/usr/bin/env python3
"""
Conferência manual, em aparelho real, da detecção de discos no Linux.

Não é teste automatizado (depende do hardware da hora): é o que o examinador
roda no Kali para VER, pela própria ferramenta (services -> core -> lsblk/udevadm),
os discos que o sistema enxerga, com a mesma identidade que entraria na cadeia
de custódia. Enumerar e identificar não exigem root.

    python3 validar_discos_linux.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from services.device_service import DeviceService  # noqa: E402

servico = DeviceService()
unidades = servico.listar_unidades_computador()

if not unidades:
    print("Nenhum disco detectado (lsblk ausente ou sem saída). Nada é afirmado.")
    sys.exit(0)

print(f"{len(unidades)} disco(s) detectado(s) pela ferramenta:\n")
for u in unidades:
    gib = u.bytes_total / (1024 ** 3)
    marca = "  <= ESTAÇÃO DO EXAMINADOR (não se pericia)" if u.e_estacao_do_examinador else ""
    print(f"  {u.caminho}  [{u.tipo_descricao}]  {gib:.2f} GiB{marca}")
    print(f"      identidade: {servico.obter_id_unidade_computador(u.caminho)}")
    print()
