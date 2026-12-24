# @category TD
# Decompile functions by entry address. Pass addresses as script args.
from ghidra.app.decompiler import DecompInterface
from ghidra.util.task import ConsoleTaskMonitor

args = getScriptArgs()
if not args:
    print("usage: DecompileAt.py <0x401000> [more...]")
else:
    dec = DecompInterface()
    dec.openProgram(currentProgram)
    mon = ConsoleTaskMonitor()
    for a in args:
        addr = toAddr(a)
        fn = getFunctionAt(addr)
        if fn is None:
            fn = getFunctionContaining(addr)
        if fn is None:
            print("=== %s : no function ===" % a)
            continue
        print("=== %s @ %s ===" % (fn.getName(), fn.getEntryPoint()))
        res = dec.decompileFunction(fn, 90, mon)
        if res is None or not res.decompileCompleted():
            print("    decompile failed")
        else:
            print(res.getDecompiledFunction().getC())
