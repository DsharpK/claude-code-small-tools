// Print callers of the given addresses (one level).
// @category TD
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.symbol.Reference;

public class Callers extends GhidraScript {
    public void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length == 0) {
            println("usage: Callers.java <0x401000> [more...]");
            return;
        }
        for (String a : args) {
            Address addr = toAddr(a);
            println("=== callers of " + a + " ===");
            Reference[] refs = getReferencesTo(addr);
            for (Reference r : refs) {
                Address from = r.getFromAddress();
                Function f = getFunctionContaining(from);
                println("   from=" + from + " func=" + (f == null ? "?" : f.getName()) +
                        " entry=" + (f == null ? "?" : f.getEntryPoint()) +
                        " type=" + r.getReferenceType());
            }
        }
    }
}
