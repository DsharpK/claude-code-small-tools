// Find functions that reference a "resources"-like string AND a file I/O import.
// @category TD
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionIterator;
import ghidra.program.model.symbol.Reference;

public class FindArchiveUsers extends GhidraScript {
    private static final String[] IO = {"CreateFileA", "CreateFileW", "ReadFile",
            "CreateFileMappingA", "MapViewOfFile", "fopen", "fread"};

    public void run() throws Exception {
        FunctionIterator fit = currentProgram.getFunctionManager().getFunctions(true);
        while (fit.hasNext() && !monitor.isCancelled()) {
            Function f = fit.next();
            boolean hasResources = false;
            boolean hasIO = false;
            String ioName = "";

            for (Address a = f.getBody().getMinAddress(); a != null && a.compareTo(f.getBody().getMaxAddress()) <= 0; a = a.add(1)) {
                Reference[] refs = getReferencesFrom(a);
                for (Reference r : refs) {
                    Address to = r.getToAddress();
                    if (to == null) continue;
                    String s = null;
                    try {
                        ghidra.program.model.listing.Data d = getDataAt(to);
                        if (d != null && d.getValue() != null) s = d.getValue().toString();
                    } catch (Exception e) { }
                    if (s != null && s.toLowerCase().contains("resources")) hasResources = true;

                    ghidra.program.model.symbol.Symbol sym = getSymbolAt(to);
                    if (sym != null) {
                        String n = sym.getName();
                        for (String io : IO) {
                            if (n.equals(io)) { hasIO = true; ioName = n; }
                        }
                    }
                }
            }

            if (hasResources && hasIO) {
                println("CANDIDATE " + f.getName() + " @ " + f.getEntryPoint() + " io=" + ioName);
            }
        }
        println("=== DONE ===");
    }
}
