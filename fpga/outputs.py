"""List the output pads of the recovered top module as C++ (outs.h); N14 (scope data) apart. inout pads are inputs of the model."""
import re, sys
v = open(sys.argv[1]).read(); h = v[:v.index(");")]; o = re.findall(r"output\s+(?:wire\s+)?(\w+)", h)
print("// %d outputs" % len(o)); print("#define OUTS(X) " + " ".join("X(%s)" % x for x in o))
