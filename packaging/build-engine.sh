#!/usr/bin/env bash
# Fabrique screenric/engine : omnivoice.cpp (MIT), le petit programme qui lit un texte avec une voix clonée.
# Il est ensuite livré avec ScreenRic. Il faut git, cmake et un compilateur C++ ; sous Windows, Git Bash.
set -euo pipefail
cd "$(dirname "$0")/.."
commit=c86095415d1b5d7983f8892799e0992a9dbce5e9
out="$PWD/screenric/engine"
if cmp -s packaging/build-engine.sh "$out/built-by"; then exit 0; fi  # déjà fait, avec ce même script
self="$PWD/packaging/build-engine.sh"

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
git init -q "$work/src"
cd "$work/src"
git fetch -q --depth 1 https://github.com/ServeurpersoCom/omnivoice.cpp "$commit"
git checkout -q FETCH_HEAD
git submodule update -q --init --depth 1
# Seule retouche : ScreenRic peut dire combien de cœurs utiliser (OMNIVOICE_THREADS).
python="$(command -v python3 || command -v python)"
"$python" - <<'PATCH'
path = "src/backend.h"
text = open(path, encoding="utf-8").read()
old = "    int n = (int) std::thread::hardware_concurrency() / 2;"
assert text.count(old) == 1
new = """    const char * wanted = getenv("OMNIVOICE_THREADS");
    int n = wanted ? atoi(wanted) : (int) std::thread::hardware_concurrency() / 2;"""
open(path, "w", encoding="utf-8", newline="\n").write("#include <stdlib.h>\n" + text.replace(old, new))
PATCH

# Le programme choisit au démarrage la version faite pour le processeur : il marche aussi sur un vieux PC.
every_cpu=(-DBUILD_SHARED_LIBS=ON -DGGML_BACKEND_DL=ON -DGGML_CPU_ALL_VARIANTS=ON)
case "$(uname -s)-$(uname -m)" in
  Linux-x86_64) options=("${every_cpu[@]}") ;;
  MINGW*-x86_64 | MSYS*-x86_64) options=("${every_cpu[@]}" -A x64) ;;
  Darwin-arm64) options=(-DBUILD_SHARED_LIBS=OFF -DGGML_METAL=ON) ;;
  *) options=(-DBUILD_SHARED_LIBS=OFF -DGGML_METAL=OFF) ;;
esac
export MACOSX_DEPLOYMENT_TARGET=13.3
jobs="$(nproc 2>/dev/null || sysctl -n hw.ncpu)"
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DGGML_NATIVE=OFF -DGGML_OPENMP=OFF -DGGML_LLAMAFILE=ON \
  -DCMAKE_BUILD_WITH_INSTALL_RPATH=ON -DCMAKE_INSTALL_RPATH='$ORIGIN' "${options[@]}" > "$work/log" 2>&1 \
  && cmake --build build --config Release --target omnivoice-tts -j "$jobs" >> "$work/log" 2>&1 \
  || { tail -40 "$work/log"; exit 1; }

rm -rf "$out"
mkdir -p "$out"
if [[ -d build/Release ]]; then  # Windows, avec les bibliothèques de Microsoft que tous les PC n'ont pas
  cp build/Release/omnivoice-tts.exe build/Release/ggml*.dll "$out/"
  for dll in msvcp140 vcruntime140 vcruntime140_1; do
    cp "$(cygpath -u "$SYSTEMROOT")/System32/$dll.dll" "$out/"
  done
else
  cp build/omnivoice-tts "$out/"
  for lib in build/libggml*.so build/libggml.so.? build/libggml-base.so.?; do
    if [[ -f "$lib" ]]; then cp -L "$lib" "$out/"; fi
  done
  rm -f "$out/libggml.so" "$out/libggml-base.so"  # les mêmes que .so.1
  strip -x "$out"/*
fi
cp LICENSE "$out/LICENSE"
cp "$self" "$out/built-by"
du -sh "$out"
