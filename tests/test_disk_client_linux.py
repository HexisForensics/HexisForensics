"""
Enumeração e identidade de disco no Linux, a partir da saída REAL do Kali.

O backend Linux (`core/computador/disk_client_linux.py`) lê `lsblk` (JSON) e
`udevadm`. Aqui as funções de PARSING são exercitadas com a saída capturada
num Kali real (pendrive Generic Flash_Disk, serial 3E91F9CD, 3,64 GiB; disco
interno `sda` com `/` montado) — sem depender de um disco no CI e sem rodar
no Windows os binários Linux. É o espelho de `interpretar_descritor_de_armazenamento`
do caminho Windows, trancado da mesma forma.
"""

import sys
from pathlib import Path

RAIZ_PROJETO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ_PROJETO))

from core.computador import disk_client_linux as dcl  # noqa: E402
from core.computador.device import descrever_identidade  # noqa: E402
from core.computador.disk_client import DRIVE_FIXED, DRIVE_REMOVABLE  # noqa: E402

falhas = []


def checar(nome, condicao):
    print(("  OK   " if condicao else " FALHA ") + nome)
    if not condicao:
        falhas.append(nome)


# lsblk -J -b -o ... — sda (interno, / montado) + sdb (pendrive removível).
# Tamanhos em bytes; rm/ro booleanos (lsblk novo do Kali).
LSBLK = """
{
  "blockdevices": [
    {"name":"sda","path":"/dev/sda","type":"disk","size":480103981056,"rm":false,"ro":false,
     "model":"SAMSUNG SSD","serial":"S4EWNF0","vendor":"ATA","fstype":null,"label":null,
     "mountpoint":null,"tran":"sata","children":[
       {"name":"sda1","path":"/dev/sda1","type":"part","size":1023410176,"rm":false,"ro":false,
        "fstype":"vfat","label":null,"mountpoint":"/boot/efi"},
       {"name":"sda2","path":"/dev/sda2","type":"part","size":454356002816,"rm":false,"ro":false,
        "fstype":"ext4","label":null,"mountpoint":"/"},
       {"name":"sda3","path":"/dev/sda3","type":"part","size":24800000000,"rm":false,"ro":false,
        "fstype":"swap","label":null,"mountpoint":"[SWAP]"}
     ]},
    {"name":"sdb","path":"/dev/sdb","type":"disk","size":3911188480,"rm":true,"ro":false,
     "model":"Flash Disk","serial":"3E91F9CD","vendor":"Generic","fstype":null,"label":null,
     "mountpoint":null,"tran":"usb","children":[
       {"name":"sdb1","path":"/dev/sdb1","type":"part","size":3909091328,"rm":true,"ro":false,
        "fstype":"vfat","label":"DADOS","mountpoint":null}
     ]}
  ]
}
"""

# udevadm info -q property -n /dev/sdb — propriedades reais capturadas no Kali.
UDEVADM = """
DEVPATH=/devices/pci0000:00/0000:00:14.0/usb1/1-1/1-1:1.0/host2/target2:0:0/2:0:0:0/block/sdb
DEVNAME=/dev/sdb
DEVTYPE=disk
ID_BUS=usb
ID_MODEL=Flash_Disk
ID_MODEL_ID=6387
ID_SERIAL=Generic_Flash_Disk_3E91F9CD-0:0
ID_SERIAL_SHORT=3E91F9CD
ID_VENDOR=Generic
ID_VENDOR_ID=058f
ID_REVISION=8.07
ID_PART_TABLE_TYPE=dos
ID_INTEGRATION=external
"""

print("\n[1] Enumeração: lsblk só lista DISCOS inteiros, não partições")
unidades = dcl.interpretar_lsblk(LSBLK)
checar("dois discos (sda, sdb), partições fora", len(unidades) == 2)
por_caminho = {u.caminho: u for u in unidades}
checar("caminho é o /dev, não letra", set(por_caminho) == {"/dev/sda", "/dev/sdb"})

sda = por_caminho.get("/dev/sda")
sdb = por_caminho.get("/dev/sdb")

print("\n[2] Estação do examinador: o disco com '/' montado")
checar("sda (tem / montado) é a estação", sda is not None and sda.e_estacao_do_sistema)
checar("sdb (pendrive) NÃO é a estação", sdb is not None and not sdb.e_estacao_do_sistema)

print("\n[3] O pendrive: removível, tamanho em bytes, FS do disco")
checar("sdb é removível (código DRIVE_REMOVABLE)", sdb.tipo_codigo == DRIVE_REMOVABLE)
checar("sda é fixo (código DRIVE_FIXED)", sda.tipo_codigo == DRIVE_FIXED)
checar("sdb tamanho exato em bytes (3.911.188.480)", sdb.bytes_total == 3911188480)
checar("disco bruto não inventa espaço livre", sdb.bytes_livres == 0)

print("\n[4] Filtro apenas_removiveis")
so_remov = dcl.interpretar_lsblk(LSBLK, apenas_removiveis=True)
checar("apenas_removiveis deixa só o pendrive", [u.caminho for u in so_remov] == ["/dev/sdb"])

print("\n[5] Identidade da mídia pelo udev (sem root)")
ident = dcl.identidade_de_props(dcl.interpretar_udevadm(UDEVADM))
checar("serial curto (3E91F9CD), não a composta", ident.numero_serie == "3E91F9CD")
checar("produto = Flash_Disk", ident.produto == "Flash_Disk")
checar("fabricante = Generic", ident.fabricante == "Generic")
checar("revisão = 8.07", ident.revisao == "8.07")
checar("barramento normalizado para USB", ident.barramento == "USB")
checar("identidade não está vazia", not ident.vazia)

print("\n[6] Texto da cadeia de custódia inclui o serial e o aviso de adaptador USB")
texto = descrever_identidade(ident, rotulo="", letra="/dev/sdb")
checar("o texto traz o serial da mídia", "3E91F9CD" in texto)
checar("barramento USB dispara o aviso de dock/adaptador", "adaptador" in texto)
checar("a posição na estação é o /dev", "/dev/sdb" in texto)

print("\n[7] Robustez: saída vazia/ruído não derruba nada")
checar("lsblk vazio -> lista vazia", dcl.interpretar_lsblk("") == [])
checar("lsblk lixo -> lista vazia", dcl.interpretar_lsblk("não é json") == [])
checar("udev vazio -> identidade vazia", dcl.identidade_de_props(dcl.interpretar_udevadm("")).vazia)

print("\n" + ("TODOS OS TESTES PASSARAM" if not falhas else f"{len(falhas)} FALHA(S): {falhas}"))
sys.exit(1 if falhas else 0)
