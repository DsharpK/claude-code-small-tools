// Find memory occurrences of keywords and print code references.
// @category TD
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.mem.Memory;
import ghidra.program.model.symbol.Reference;

public class FindRefs extends GhidraScript {
    public void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length == 0) {
            println("usage: FindRefs.java <keyword> [more...]");
            return;
        }
        Memory mem = currentProgram.getMemory();
        for (String kw : args) {
            println("=== keyword: " + kw + " ===");
            byte[] pat = kw.getBytes("ASCII");
            Address addr = currentProgram.getMinAddress();
            int hits = 0;
            while (addr != null && hits < 30) {
                Address hit = mem.findBytes(addr, pat, null, true, monitor);
                if (hit == null) break;
                Reference[] refs = getReferencesTo(hit);
                for (Reference r : refs) {
                    Address from = r.getFromAddress();
                    Function f = getFunctionContaining(from);
                    println("   hit@" + hit + " from=" + from +
                            " func=" + (f == null ? "?" : f.getName()) +
                            " entry=" + (f == null ? "?" : f.getEntryPoint()) +
                            " type=" + r.getReferenceType());
                }
                hits++;
                addr = hit.add(1);
            }
            println("-- hits=" + hits);
        }
    }
}
