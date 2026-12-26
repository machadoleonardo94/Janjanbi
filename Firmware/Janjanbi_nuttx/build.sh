#!/usr/bin/env bash
# Fetches the tools into work/ and builds the firmware. Linux x86-64.
#   ./build.sh            build
#   ./build.sh clean      configure again from defconfig, then build
#   ./build.sh flash /dev/ttyACM0
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
ROOT=$PWD TAG=nuttx-13.1.1
GCC=xpack-riscv-none-elf-gcc-13.2.0-2
GCC_SHA=52545afb900200fbf65fe05f7ce7090b8a42c64091f4f5d43cae6bb68ea2434a

case $ROOT in *" "*) echo "Move this folder to a path without spaces."; exit 1;; esac
[ "$(uname -sm)" = "Linux x86_64" ] || { echo "This script needs Linux on x86-64."; exit 1; }
for t in git curl make cc python3 xxd kconfig-tweak; do command -v $t >/dev/null || missing=1; done
if [ -n "${missing:-}" ] || ! python3 -c 'import ensurepip' 2>/dev/null; then
  echo "Install the basics first, then run this again:"
  echo "  sudo apt install build-essential git curl python3-venv xxd kconfig-frontends"
  exit 1
fi

mkdir -p work
echo "== Testing the logic on this computer"
cc -Wall -Wextra -Iapps/janjanbi tests/test_logic.c apps/janjanbi/logic.c -o work/test_logic
work/test_logic || { echo "Logic test failed"; exit 1; }

[ -d work/nuttx ] || git clone --depth 1 --branch $TAG https://github.com/apache/nuttx.git work/nuttx
[ -d work/apps ] || git clone --depth 1 --branch $TAG https://github.com/apache/nuttx-apps.git work/apps
ln -sfn ../../apps/janjanbi work/apps/external

if [ ! -d work/$GCC ]; then
  echo "== Downloading the RISC-V compiler (515 MB)"
  curl -fL -o work/gcc.tar.gz https://github.com/xpack-dev-tools/riscv-none-elf-gcc-xpack/releases/download/v13.2.0-2/$GCC-linux-x64.tar.gz
  echo "$GCC_SHA  work/gcc.tar.gz" | sha256sum -c
  tar -C work -xzf work/gcc.tar.gz
  rm work/gcc.tar.gz
fi

if [ ! -f work/venv/ready ]; then
  python3 -m venv work/venv
  work/venv/bin/pip install -q 'esptool==4.8.1' kconfiglib
  touch work/venv/ready
fi
export PATH=$ROOT/work/venv/bin:$ROOT/work/$GCC/bin:$PATH

cd work/nuttx
if [ "${1:-}" = clean ] && [ -f .config ]; then make distclean; fi
[ -f .config ] || ./tools/configure.sh -l ../../boards/janjanbi/configs/main

# NuttX drops unknown options without an error, so check them.
bad=0
while IFS= read -r line; do
  case $line in
    CONFIG_*) grep -qxF "$line" .config || { echo "Not applied: $line"; bad=1; } ;;
    "# CONFIG_"*) o=${line#\# }; ! grep -q "^${o%% *}=y" .config || { echo "Still on: ${o%% *}"; bad=1; } ;;
  esac
done < "$ROOT/boards/janjanbi/configs/main/defconfig"
[ $bad = 0 ] || { echo "Fix defconfig, then run: ./build.sh clean"; exit 1; }

make -j"$(nproc)"
ls -l nuttx.bin

if [ "${1:-}" = flash ]; then
  make flash ESPTOOL_PORT="${2:?Give the port, for example /dev/ttyACM0}" ESPTOOL_BINDIR=./
fi
