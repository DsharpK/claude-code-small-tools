// Find functions whose instructions use four given scalar constants.
// @category TD
import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionIterator;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.listing.InstructionIterator;
import ghidra.program.model.scalar.Scalar;

public class FindFourConsts extends GhidraScript {
    public void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length < 4) {
            println("usage: FindFourConsts.java <c1> <c2> <c3> <c4>");
            return;
        }
        long[] cs = new long[] { Long.decode(args[0]), Long.decode(args[1]), Long.decode(args[2]), Long.decode(args[3]) };
        FunctionIterator fit = currentProgram.getFunctionManager().getFunctions(true);
        int found = 0;
        while (fit.hasNext() && !monitor.isCancelled()) {
            Function f = fit.next();
            if (f.isThunk()) continue;
            boolean[] has = new boolean[4];
            InstructionIterator iit = currentProgram.getListing().getInstructions(f.getBody(), true);
            while (iit.hasNext()) {
                Instruction ins = iit.next();
                for (int i = 0; i < ins.getNumOperands(); i++) {
                    for (Object o : ins.getOpObjects(i)) {
                        if (!(o instanceof Scalar)) continue;
                        long v = ((Scalar) o).getUnsignedValue();
                        for (int k = 0; k < 4; k++) if (v == cs[k]) has[k] = true;
                    }
                }
                if (has[0] && has[1] && has[2] && has[3]) break;
            }
            if (has[0] && has[1] && has[2] && has[3]) {
                println("FOUR " + f.getName() + " @ " + f.getEntryPoint());
                found++;
            }
        }
        println("=== found " + found + " ===");
    }
}
