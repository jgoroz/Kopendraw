#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
# Prefer Clang with ARM support and LLD. Some Fedora systems ship
# a ROCm frontend that needs the system LLVM library to emit ARM code.
if ! command -v clang >/dev/null 2>&1; then PATH="/usr/lib64/rocm/llvm/bin:$PATH"; fi
set -- -target armv7-linux-gnueabihf -march=armv7-a -marm -mfloat-abi=soft -ffreestanding -fno-builtin -fno-stack-protector -fomit-frame-pointer -fno-unwind-tables -fno-asynchronous-unwind-tables -fno-pic -Os -Wall -Wextra -Werror kobo/tinta.c
if clang --print-targets | grep -qw arm; then
    clang "$@" -c -o "$tmp/tinta.o"
else
    clang "$@" -S -emit-llvm -o "$tmp/tinta.ll"
    python3 tools/llvm_arm.py "$tmp/tinta.ll" "$tmp/tinta.o"
fi
ld.lld -m armelf_linux_eabi --build-id=none -static -s -z noexecstack "$tmp/tinta.o" -o "$tmp/tinta-arm"
cp "$tmp/tinta-arm" kobo/tinta-arm
chmod +x kobo/tinta-arm
