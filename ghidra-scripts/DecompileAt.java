// Decompile functions by entry address. Pass addresses as script args.
// @category TD
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.util.task.ConsoleTaskMonitor;

public class DecompileAt extends GhidraScript {
    public void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length == 0) {
            println("usage: DecompileAt.java <0x401000> [more...]");
            return;
        }

        DecompInterface dec = new DecompInterface();
        dec.openProgram(currentProgram);
        ConsoleTaskMonitor mon = new ConsoleTaskMonitor();

        for (String a : args) {
            Address addr = toAddr(a);
            Function fn = getFunctionAt(addr);
            if (fn == null) fn = getFunctionContaining(addr);
            if (fn == null) {
                println("=== " + a + " : no function ===");
                continue;
            }
            println("=== " + fn.getName() + " @ " + fn.getEntryPoint() + " ===");
            DecompileResults res = dec.decompileFunction(fn, 90, mon);
            if (res == null || !res.decompileCompleted()) {
                println("    decompile failed");
            } else {
                println(res.getDecompiledFunction().getC());
            }
        }
    }
}
