"""Optional LLVM backend for Clang builds without the ARM target."""

import ctypes as C
import ctypes.util
import sys

lib = C.CDLL(ctypes.util.find_library("LLVM-23") or "libLLVM-23.so")
P, S, I, R = C.c_void_p, C.c_char_p, C.c_int, C.byref


def fn(name, ret, *types):
    f = getattr(lib, "LLVM" + name)
    f.argtypes, f.restype = list(types), ret
    return f


for suffix in ["TargetInfo", "Target", "TargetMC", "AsmParser", "AsmPrinter"]:
    fn("InitializeARM" + suffix, None)()


def ok(n):
    if n:
        raise SystemExit(err.value.decode() if err.value else n)


ctx = fn("ContextCreate", P)()
buf, module, target, err = P(), P(), P(), S()
ok(fn("CreateMemoryBufferWithContentsOfFile", I, S, P, P)(sys.argv[1].encode(), R(buf), R(err)))
ok(fn("ParseIRInContext", I, P, P, P, P)(ctx, buf, R(module), R(err)))
triple = b"armv7-unknown-linux-gnueabihf"
ok(fn("GetTargetFromTriple", I, S, P, P)(triple, R(target), R(err)))
machine = fn("CreateTargetMachine", P, P, S, S, S, I, I, I)(
    target, triple, b"cortex-a7", b"+vfp3", 2, 1, 0
)
ok(
    fn("TargetMachineEmitToFile", I, P, P, S, I, P)(
        machine, module, sys.argv[2].encode(), 1, R(err)
    )
)
