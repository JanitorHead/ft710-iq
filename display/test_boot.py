"""Boot the DISPLAY image from its reset vector in upstream's emulator (tools/display_boot_emu.py), original and modified.
usage: test_boot.py MILLIONS_OF_INSTRUCTIONS SEED...
1. original: who touches the RAM the relay lives in (0x2042BC10.., only the reset copy may) and the RAM it uses (0x605E1000..0x605FFFFF);
2. modified: it must get as far as the original, load the relay from flash, keep it intact, and run the hooks.
What is about Yaesu's own image is the same each time: it is kept in out/display/boot.json."""
import hashlib, json, os, sys
from concurrent.futures import ProcessPoolExecutor
sys.path[:0] = ["upstream/tools", "display"]; import display_boot_emu as E, fast
E.LIBSPACE_END = 0; N = int(sys.argv[1]) * 1000000; O = "upstream/build/FT-710_DISPLAY_V0108.bin"; M = "out/display/display_iq.bin"; NONE = (0x2097F000, 0x20980000)
funcs = sorted((int(r[0], 16), r[1]) for r in E.read_tsv("upstream/decomp/display/functions.tsv")[1:] if int(r[0], 16) >= E.BASE)
def name(a):
    k = [n for f, n in funcs if f <= a]; return k[-1] if k else hex(a)
def job(j):
    what, seed = j; o, m = open(O, "rb").read(), open(M, "rb").read(); relay = m[len(o):]; at = E.BASE + len(o)
    hooks = [int.from_bytes(relay[k:k + 4], "little") for k in range(0, 20, 4)]; watch = {"code": (0x2042C000, 0x20440000), "ring": (0x207E1000, 0x20800000)}.get(what, NONE)
    b = E.Boot(m if what == "modified" else o, seed, watch, 50000); fast.speed_up(b); fast.watch_blocks(b); b.run(N); assert not b.S.fault, "exception %d" % b.S.fault
    tasks = sum(b.uc.mem_read(0x208DBBA0 + 4 * k, 4) != b"\0\0\0\0" for k in range(64)); r = "%s, seed %d: stop %s, %d tasks, %d functions, GUI %s" % (what, seed, b.stop or "budget", tasks, len(b.reached({a for a, _ in funcs} - set(hooks))), bool(b.reached([0x20130188])))
    if what in ("code", "ring"): r += "; RAM touched by: %s" % (sorted({(w[0], name(w[4])) for w in b.watched}) or "nobody")
    if what == "modified": r += "; relay loaded and intact: %s; hooks run: %s" % ([bytes(b.uc.mem_read(at, len(relay)))[s] == relay[s] for s in (slice(20), slice(24, None))] == [True, True], [bool(b.reached([h])) for h in hooks])
    return r
if __name__ == "__main__":
    K = "out/display/boot.json"; h = hashlib.sha256(b"".join(open(f, "rb").read() for f in (O, E.__file__, __file__, "display/fast.c", "display/fast.py"))).hexdigest(); kept = json.load(open(K)) if os.path.exists(K) else {}
    jobs = [(w, int(s)) for s in sys.argv[2:] for w in ("modified", "original", "code", "ring")]; key = lambda j: "%s %s %d %d" % (h, j[0], j[1], N); todo = [j for j in jobs if key(j) not in kept]
    with ProcessPoolExecutor(int(os.environ.get("JOBS", 3))) as p:
        for j, r in zip(todo, p.map(job, todo)):
            if j[0] != "modified": kept[key(j)] = r
            else: print(r, flush=True)
    for j in jobs: j[0] != "modified" and print(kept[key(j)], flush=True)
    json.dump(kept, open(K, "w"))
