import sys, random
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import hdlsim
from hdlsim import Composite, ROM32K, Keyboard, alu, M16

CAP = Path(sys.argv[1])
hdlsim.HDL_DIR = CAP / "hdl"
ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok &= bool(cond)

# ---------------------------------------------------------------- 1. CPU vs reference model
cpu = Composite("CPU")
A = D = PC = 0
rng = random.Random(30)
mismatch = None
for step in range(20000):
    if rng.random() < 0.4:
        ins = rng.randrange(0, 0x8000)                      # A-instruction
    else:
        ins = 0xE000 | rng.randrange(0, 0x2000)              # C-instruction
    inM = rng.randrange(0, 0x10000)
    reset = int(rng.random() < 0.02)
    got = cpu.eval({"inM": inM, "instruction": ins, "reset": reset})
    # reference
    if ins >> 15:
        c = ins >> 6 & 0x3F
        y = inM if ins >> 12 & 1 else A
        r = alu({"x": D, "y": y, "zx": c >> 5 & 1, "nx": c >> 4 & 1, "zy": c >> 3 & 1,
                 "ny": c >> 2 & 1, "f": c >> 1 & 1, "no": c & 1})
        out = r["out"]; s = out - 0x10000 if out & 0x8000 else out
        j = ins & 7
        jump = (j & 4 and s < 0) or (j & 2 and s == 0) or (j & 1 and s > 0)
        exp = {"outM": out, "writeM": ins >> 3 & 1, "addressM": A & 0x7FFF, "pc": PC & 0x7FFF}
        nA = out if ins >> 5 & 1 else A
        nD = out if ins >> 4 & 1 else D
        nPC = A if jump else PC + 1
    else:
        exp = {"writeM": 0, "addressM": A & 0x7FFF, "pc": PC & 0x7FFF}
        nA, nD, nPC = ins, D, PC + 1
    if reset: nPC = 0
    for k, v in exp.items():
        if got[k] != v and mismatch is None:
            mismatch = (step, format(ins, "016b"), k, got[k], v)
    cpu.tick()
    A, D, PC = nA, nD, nPC & M16
check(f"CPU.hdl matches reference on 20000 random instructions {mismatch or ''}", mismatch is None)

# ---------------------------------------------------------------- 2. Memory map
mem = Composite("Memory")
def mw(addr, val):
    mem.eval({"in": val, "load": 1, "address": addr}); mem.tick()
def mr(addr): return mem.eval({"in": 0, "load": 0, "address": addr})["out"]
mw(0, 111); mw(16383, 222); mw(16384, 333); mw(24575, 444)
Keyboard.key = 75
check("Memory: RAM[0], RAM[16383]", (mr(0), mr(16383)) == (111, 222))
check("Memory: Screen[16384], Screen[24575]", (mr(16384), mr(24575)) == (333, 444))
check("Memory: Keyboard at 24576", mr(24576) == 75)
scr = next(mem.find(hdlsim.BUILTINS["Screen"]))
check("Memory: screen write lands in Screen chip", scr.mem[0] == 333 and scr.mem[8191] == 444)
mw(24576, 999)
check("Memory: writing to keyboard address changes nothing", mr(24576) == 75 and mr(0) == 111)
Keyboard.key = 0

# ---------------------------------------------------------------- 3. Computer running programs
def run(hackfile, cycles, ram_init=None):
    ROM32K.program = [int(l, 2) for l in open(hackfile) if l.strip()]
    comp = Composite("Computer")
    ram = next(comp.find(hdlsim.BUILTINS["RAM16K"]))
    screen = next(comp.find(hdlsim.BUILTINS["Screen"]))
    for k, v in (ram_init or {}).items(): ram.mem[k] = v
    comp.eval({"reset": 1}); comp.tick()
    for _ in range(cycles):
        comp.eval({"reset": 0}); comp.tick()
    return ram.mem, screen.mem

r, _ = run(CAP / "tests/Add.hack", 20)
check("Computer + Add.hack: RAM[0] = 5", r[0] == 5)
r, _ = run(CAP / "tests/Max.hack", 30, {0: 3, 1: 5})
check("Computer + Max.hack: max(3,5) = 5", r[2] == 5)
r, _ = run(CAP / "tests/Max.hack", 30, {0: 23456, 1: 12345})
check("Computer + Max.hack: max(23456,12345) = 23456", r[2] == 23456)
_, s = run(CAP / "tests/Rect.hack", 100, {0: 4})
check("Computer + Rect.hack: 4 rows x 16 px at top-left",
      [s[i * 32] for i in range(5)] == [M16, M16, M16, M16, 0] and sum(map(bool, s)) == 4)
# Box.hack: run with no key, then hold a key, then release it
ROM32K.program = [int(l, 2) for l in open(CAP / "box/Box.hack") if l.strip()]
comp = Composite("Computer")
s = next(comp.find(hdlsim.BUILTINS["Screen"])).mem
comp.eval({"reset": 1}); comp.tick()
def cycles(n):
    for _ in range(n):
        comp.eval({"reset": 0}); comp.tick()
Keyboard.key = 0; cycles(1500)
check("Computer + Box.hack, no key: screen stays white", not any(s))
Keyboard.key = 75; cycles(1500)
words = [i for i, v in enumerate(s) if v]
exp = [(30 + r) * 32 + w for r in range(20) for w in range(3)]
check("Computer + Box.hack, key held: 48x20 box at rows 30-49 (60 words, all -1)",
      words == exp and all(s[i] == M16 for i in exp))
Keyboard.key = 0; cycles(1500)
check("Computer + Box.hack, key released: box cleared", not any(s))

print("\nALL PASSED" if ok else "\nSOME FAILED"); sys.exit(0 if ok else 1)
