#!/usr/bin/env bash
# Prepara o ambiente do kit. Uso: ./setup_env.sh [pasta_destino]   (padrão: ./env)
# Requisitos: python3 >= 3.10 com numpy, Pillow, opencv-python, attrs; git; curl.
# Funciona mesmo sem pip (só precisa de git/curl até o GitHub).
set -euo pipefail
ENV="${1:-./env}"; mkdir -p "$ENV/src" "$ENV/pylib" "$ENV/models"
ENV="$(cd "$ENV" && pwd)"; KIT="$(cd "$(dirname "$0")" && pwd)"

clone() { # repo commit dir
  [ -d "$ENV/src/$3/.git" ] || GIT_LFS_SKIP_SMUDGE=1 git clone -q https://github.com/$1 "$ENV/src/$3"
  git -C "$ENV/src/$3" -c advice.detachedHead=false checkout -q "$2"
}
# Versões fixadas (testadas). UnityPy é puro Python; as dependências compiladas viram stubs.
clone K0lb3/UnityPy        af1503d42776da0fcbd166e73497ed6064c3a060 UnityPy
clone fsspec/filesystem_spec 4c2e6538eb04988a9444f151e0b7180c4d21872e filesystem_spec
clone K0lb3/tpk_ar         42f247847993b822000d8c09b35ac72451a0353a tpk_ar
ln -sfn "$ENV/src/UnityPy/UnityPy"          "$ENV/pylib/UnityPy"
ln -sfn "$ENV/src/filesystem_spec/fsspec"   "$ENV/pylib/fsspec"
ln -sfn "$ENV/src/tpk_ar/tpk_ar"            "$ENV/pylib/tpk_ar"

# Modelos Real-ESRGAN compactos (release oficial v0.2.5.0), com SHA-256 conferido
for spec in \
  "realesr-general-x4v3 8dc7edb9ac80ccdc30c3a5dca6616509367f05fbc184ad95b731f05bece96292" \
  "realesr-general-wdn-x4v3 1641f8c4464b9f097c9fdda5589273713f67cf59f3d909e0bd688f0cee269dca" \
  "realesr-animevideov3 b8a8376811077954d82ca3fcf476f1ac3da3e8a68a4f4d71363008000a18b75d"; do
  set -- $spec; M="$ENV/models/$1.pth"
  [ -f "$M" ] || curl -sSL --fail -o "$M" "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/$1.pth"
  echo "$2  $M" | sha256sum -c -
done

echo "$ENV" > "$KIT/.env_path"
python3 -I "$KIT/tcgup/selftest.py"
echo "Ambiente pronto em $ENV"
