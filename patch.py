"""The difference between Yaesu's firmware and ours, without a byte of Yaesu's: what has to be XORed at each offset, and the SHA-256 of both ends.
    patch.py make STOCK.bin NEW.bin NAME.SFL "TITLE" OUT.patch     decoded images (upstream/tools/sfl_decode.py) and the name of the update file
    patch.py apply FIRMWARE.zip|STOCK.SFL FILE.patch FOLDER        from Yaesu's own download to an update file; stops if anything does not match
It never talks to a radio. The .SFL it writes contains Yaesu's firmware: it is for your own radio, do not share it."""
import hashlib, os, subprocess, sys, tempfile, zipfile
T = os.path.join(os.path.dirname(os.path.abspath(__file__)), "upstream/tools/"); sha = lambda b: hashlib.sha256(b).hexdigest(); read = lambda p: open(p, "rb").read()

def make(stock, new, name, title, out):
    a, b = read(stock), read(new); n = max(len(a), len(b)); assert len(b) >= len(a); x = (int.from_bytes(a.ljust(n, b"\0"), "big") ^ int.from_bytes(b, "big")).to_bytes(n, "big"); rows = []; i = 0
    while i < n:
        if not x[i]: i += 1; continue
        j = i + 1
        while j < n and j - i < 32 and any(x[j:j + 4]): j += 1
        rows.append("%06X %s" % (i, x[i:j].rstrip(b"\0").hex())); i = j
    open(out, "w").write("# %s\nfile %s\nstock %s\nresult %s\nlength %d\n%s\n" % (title, name, sha(a), sha(b), n, "\n".join(rows))); print("%s: %d rows, %d bytes changed" % (out, len(rows), n - x.count(0)))

def apply(source, patch, folder):
    head, rows = {}, []
    for l in open(patch):
        if l[0] != "#" and l.strip(): k, v = l.split(); (rows.append((int(k, 16), bytes.fromhex(v))) if k.isupper() or k.isdigit() else head.__setitem__(k, v))
    kind = head["file"].split("_")[1]; out = os.path.join(folder, head["file"])
    with tempfile.TemporaryDirectory() as d:
        sfl = source
        if zipfile.is_zipfile(source):
            z = zipfile.ZipFile(source); name = [n for n in z.namelist() if n.split("/")[-1].startswith("FT-710_%s_" % kind) and n.upper().endswith(".SFL")]; assert len(name) == 1, "no single FT-710_%s file in %s" % (kind, source); sfl = d + "/stock.SFL"; open(sfl, "wb").write(z.read(name[0]))
        run = lambda *k: subprocess.run([sys.executable, "-I", *k], check=True, stdout=subprocess.DEVNULL); run(T + "sfl_decode.py", sfl, d + "/a.bin"); b = bytearray(read(d + "/a.bin"))
        if sha(b) != head["stock"]: raise SystemExit("this is not the firmware version the patch was made for: nothing written")
        b += bytes(int(head["length"]) - len(b))
        for at, x in rows:
            for i, v in enumerate(x): b[at + i] ^= v
        if sha(b) != head["result"]: raise SystemExit("the result does not match: damaged patch, nothing written")
        open(d + "/b.bin", "wb").write(b); run(T + "sfl_encode.py", "--header-from", sfl, d + "/b.bin", d + "/" + head["file"]); run(T + "sfl_encode.py", "--check", d + "/" + head["file"]); os.makedirs(folder, exist_ok=True); open(out, "wb").write(read(d + "/" + head["file"]))
    print("%s: made from %s, passes the checks of the radio's own updater" % (out, source))

if __name__ == "__main__":
    if sys.argv[1:2] == ["make"] and len(sys.argv) == 7: make(*sys.argv[2:])
    elif sys.argv[1:2] == ["apply"] and len(sys.argv) == 5: apply(*sys.argv[2:])
    else: raise SystemExit(__doc__)
