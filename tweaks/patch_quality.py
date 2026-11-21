#!/usr/bin/env python3
"""
patch_quality.py - Ajusta anti-aliasing (MSAA) e vSync no globalgamemanagers
do Pokemon TCG Live, com patch cirurgico de bytes (tamanho do arquivo intacto).

Por que cirurgico: re-serializar o arquivo inteiro com UnityPy muda o tamanho
e pode corromper outros objetos (ex.: PlayerSettings). Aqui a gente so LOCALIZA
o offset de cada campo (usando o UnityPy como fonte da verdade) e sobrescreve
os 4 bytes do inteiro no lugar. Nada mais no arquivo e tocado.

Os offsets NAO sao cravados: eles mudam a cada build do jogo. O localizador
(_find_offsets) descobre sozinho onde vSyncCount e antiAliasing ficam, para
qualquer build, via "diff probe": muda o campo para um sentinela, re-serializa
so o objeto QualitySettings e ve quais bytes mudaram.

Uso:
  # ver estado atual + offsets detectados (nao altera nada)
  python patch_quality.py --file <globalgamemanagers> --show

  # ligar MSAA 8x e deixar vSync desligado, nos dois niveis de qualidade
  python patch_quality.py --file <globalgamemanagers> --aa 8 --vsync 0

  # so vSync no nivel Ultra
  python patch_quality.py --file <globalgamemanagers> --vsync 1 --level ultra

  # reverter usando o backup .bak criado no primeiro patch
  python patch_quality.py --file <globalgamemanagers> --restore

Requer UnityPy (mesmo ambiente do upscale). Veja upscale/setup_env.sh.
"""
import argparse, copy, os, struct, sys, shutil

# Valores validos de MSAA no Unity QualitySettings.antiAliasing
AA_VALIDOS = {0, 2, 4, 8}   # 0 = desligado


def _load_unitypy():
    # 1) tenta o shim do proprio projeto (resolve deps/CommonString do UnityPy)
    here = os.path.dirname(os.path.abspath(__file__))
    up = os.path.join(here, os.pardir, "upscale")
    if os.path.isdir(up) and up not in sys.path:
        sys.path.insert(0, up)
    try:
        from tcgup.compat import load_unitypy
        return load_unitypy()
    except Exception:
        pass
    # 2) UnityPy instalado normalmente (pip install UnityPy)
    try:
        import UnityPy
        return UnityPy
    except ImportError:
        sys.exit("UnityPy nao encontrado. Ative o ambiente do projeto "
                 "(upscale/setup_env.sh) ou faca 'pip install UnityPy'.")


def _qs(env):
    objs = [o for o in env.objects if o.type.name == "QualitySettings"]
    if not objs:
        sys.exit("QualitySettings nao encontrado no arquivo. "
                 "Esse e mesmo o globalgamemanagers?")
    return objs[0]


def _find_offsets(path):
    """Descobre, para a build atual, o offset absoluto (no arquivo) de
    vSyncCount e antiAliasing de cada nivel de qualidade. Build-independente.

    Retorna: (niveis, offsets) onde
      niveis  = [{'name':..., 'vSyncCount':..., 'antiAliasing':...}, ...]
      offsets = {(campo, indice_nivel): offset_no_arquivo}
    """
    UnityPy = _load_unitypy()
    env = UnityPy.load(path)
    qs = _qs(env)
    base = qs.byte_start
    raw0 = qs.get_raw_data()
    tree = qs.read_typetree()
    niveis = [{"name": lv.get("name"),
               "vSyncCount": lv.get("vSyncCount"),
               "antiAliasing": lv.get("antiAliasing")}
              for lv in tree["m_QualitySettings"]]

    offsets = {}
    SENTINELA = 0x51525354
    for campo in ("vSyncCount", "antiAliasing"):
        for i in range(len(niveis)):
            env2 = UnityPy.load(path)       # recomeca limpo a cada sonda
            qs2 = _qs(env2)
            t2 = copy.deepcopy(qs2.read_typetree())
            t2["m_QualitySettings"][i][campo] = SENTINELA
            qs2.save_typetree(t2)
            data = env2.file.save()         # re-serializa (so para medir)
            env3 = UnityPy.load(data)
            raw1 = _qs(env3).get_raw_data()
            diffs = [k for k in range(min(len(raw0), len(raw1)))
                     if raw0[k] != raw1[k]]
            if not diffs:
                sys.exit(f"Nao consegui localizar {campo} do nivel {i}.")
            offsets[(campo, i)] = base + diffs[0]
    return niveis, offsets


def _niveis_alvo(level, niveis):
    if level == "all":
        return list(range(len(niveis)))
    for i, lv in enumerate(niveis):
        if (lv["name"] or "").lower() == level.lower():
            return [i]
    sys.exit(f"Nivel '{level}' nao existe. Disponiveis: "
             + ", ".join(repr(lv['name']) for lv in niveis))


def _ler_int(data, off):
    return struct.unpack_from("<i", data, off)[0]


def cmd_show(path):
    niveis, offsets = _find_offsets(path)
    print(f"Arquivo: {path} ({os.path.getsize(path)} bytes)")
    print(f"Niveis de qualidade: {len(niveis)}")
    for i, lv in enumerate(niveis):
        vo = offsets[("vSyncCount", i)]
        ao = offsets[("antiAliasing", i)]
        print(f"  [{i}] {lv['name']!r:10} "
              f"antiAliasing={lv['antiAliasing']} (offset {ao})  "
              f"vSyncCount={lv['vSyncCount']} (offset {vo})")


def cmd_patch(path, aa, vsync, level, no_backup):
    niveis, offsets = _find_offsets(path)
    alvo = _niveis_alvo(level, niveis)

    data = bytearray(open(path, "rb").read())
    tam0 = len(data)
    mudancas = []
    for i in alvo:
        if aa is not None:
            off = offsets[("antiAliasing", i)]
            antes = _ler_int(data, off)
            struct.pack_into("<i", data, off, aa)
            mudancas.append((niveis[i]["name"], "antiAliasing", antes, aa, off))
        if vsync is not None:
            off = offsets[("vSyncCount", i)]
            antes = _ler_int(data, off)
            struct.pack_into("<i", data, off, vsync)
            mudancas.append((niveis[i]["name"], "vSyncCount", antes, vsync, off))

    if not mudancas:
        sys.exit("Nada para fazer: passe --aa e/ou --vsync.")

    # seguranca: so os bytes previstos podem ter mudado, tamanho igual
    orig = open(path, "rb").read()
    assert len(data) == tam0, "tamanho mudou (nao deveria)"
    esperados = set()
    for _, _, _, _, off in mudancas:
        esperados.update(range(off, off + 4))
    reais = {k for k in range(tam0) if data[k] != orig[k]}
    if not reais <= esperados:
        sys.exit("ABORTADO: bytes inesperados mudariam. Nada foi gravado.")

    if not no_backup:
        bak = path + ".bak"
        if not os.path.exists(bak):
            shutil.copy2(path, bak)
            print(f"Backup criado: {bak}")
        else:
            print(f"Backup ja existe (mantido): {bak}")

    open(path, "wb").write(data)
    print("Patch aplicado:")
    for nome, campo, antes, depois, off in mudancas:
        print(f"  {nome:10} {campo}: {antes} -> {depois} (offset {off})")
    print(f"Tamanho do arquivo: {tam0} bytes (inalterado). "
          f"Bytes alterados: {len(reais)}")


def cmd_restore(path):
    bak = path + ".bak"
    if not os.path.exists(bak):
        sys.exit(f"Backup nao encontrado: {bak}")
    shutil.copy2(bak, path)
    print(f"Restaurado de {bak}.")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", required=True, help="caminho do globalgamemanagers")
    ap.add_argument("--aa", type=int, choices=sorted(AA_VALIDOS),
                    help="MSAA: 0 (off), 2, 4 ou 8")
    ap.add_argument("--vsync", type=int, choices=[0, 1],
                    help="vSync: 0 (off, destrava o cap de fps) ou 1 (on)")
    ap.add_argument("--level", default="all",
                    help="'all' (padrao) ou o nome do nivel (ex.: Ultra, Medium)")
    ap.add_argument("--show", action="store_true",
                    help="so mostra valores atuais e offsets, nao altera")
    ap.add_argument("--restore", action="store_true",
                    help="restaura do backup .bak")
    ap.add_argument("--no-backup", action="store_true",
                    help="nao cria .bak (nao recomendado)")
    a = ap.parse_args()

    if not os.path.isfile(a.file):
        sys.exit(f"Arquivo nao encontrado: {a.file}")
    if a.restore:
        cmd_restore(a.file)
    elif a.show or (a.aa is None and a.vsync is None):
        cmd_show(a.file)
    else:
        cmd_patch(a.file, a.aa, a.vsync, a.level, a.no_backup)


if __name__ == "__main__":
    main()
