// Find functions whose instructions use two given scalar constants.
// @category TD
import ghidra.app.script.GhidraScript;
import ghidra.program.model.lang.OperandType;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionIterator;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.listing.InstructionIterator;

public class FindConstPairs extends GhidraScript {
    public void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length < 2) {
            println("usage: FindConstPairs.java <0x4000> <0x801> [0x11]");
            return;
        }
        long c1 = Long.decode(args[0]);
        long c2 = Long.decode(args[1]);
        Long c3 = args.length > 2 ? Long.decode(args[2]) : null;

        FunctionIterator fit = currentProgram.getFunctionManager().getFunctions(true);
        int found = 0;
        while (fit.hasNext() && !monitor.isCancelled()) {
            Function f = fit.next();
            if (f.isThunk()) continue;
            boolean has1 = false, has2 = false, has3 = (c3 == null);
            InstructionIterator iit = currentProgram.getListing().getInstructions(f.getBody(), true);
            while (iit.hasNext()) {
                Instruction ins = iit.next();
                int n = ins.getNumOperands();
                for (int i = 0; i < n; i++) {
                    if (ins.getOperandType(i) == 0) continue;
                    long[] vals = ins.getOpObjects(i).length == 0 ? null : null;
                    ghidra.program.model.scalar.Scalar sc = null;
                    Object[] objs = ins.getOpObjects(i);
                    for (Object o : objs) {
                        if (o instanceof ghidra.program.model.scalar.Scalar) {
                            sc = (ghidra.program.model.scalar.Scalar) o;
                        }
                    }
                    if (sc == null) continue;
                    long v = sc.getUnsignedValue();
                    if (v == c1) has1 = true;
                    if (v == c2) has2 = true;
                    if (c3 != null && v == c3.longValue()) has3 = true;
                }
                if (has1 && has2 && has3) break;
            }
            if (has1 && has2 && has3) {
                println("PAIR " + f.getName() + " @ " + f.getEntryPoint());
                found++;
            }
        }
        println("=== found " + found + " ===");
    }
}
