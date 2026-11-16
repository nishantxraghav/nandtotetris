"""Tiny HDL interpreter for verifying CPU.hdl / Memory.hdl / Computer.hdl.

Composite chips are parsed from the real .hdl files; Project 1-3 chips use
Python builtins (as the official simulator's builtin implementations do).
"""
import re, sys, random
from pathlib import Path

M16 = 0xFFFF
def bits(v, n): return v & ((1 << n) - 1)

# ---------------------------------------------------------------- builtins
class Builtin:
    clocked = False
    def __init__(self): self.inp = {}
    def tick(self): pass

def comb(fn, ins, outs):
    class C(Builtin):
        IN, OUT = ins, outs
        def eval(self, i): self.inp = i; return fn(i)
    return C

def alu(i):
    x, y = i["x"], i["y"]
    if i["zx"]: x = 0
    if i["nx"]: x = ~x & M16
    if i["zy"]: y = 0
    if i["ny"]: y = ~y & M16
    o = (x + y) & M16 if i["f"] else x & y
    if i["no"]: o = ~o & M16
    return {"out": o, "zr": int(o == 0), "ng": o >> 15}

class Reg(Builtin):
    clocked = True
    IN, OUT = {"in": 16, "load": 1}, {"out": 16}
    def __init__(self): super().__init__(); self.v = 0
    def eval(self, i): self.inp = i; return {"out": self.v}
    def tick(self):
        if self.inp.get("load"): self.v = self.inp["in"]

class PCb(Builtin):
    clocked = True
    IN, OUT = {"in": 16, "load": 1, "inc": 1, "reset": 1}, {"out": 16}
    def __init__(self): super().__init__(); self.v = 0
    def eval(self, i): self.inp = i; return {"out": self.v}
    def tick(self):
        i = self.inp
        if i["reset"]: self.v = 0
        elif i["load"]: self.v = i["in"]
        elif i["inc"]: self.v = (self.v + 1) & M16

def ram(n):
    class R(Builtin):
        clocked = True
        IN, OUT = {"in": 16, "load": 1, "address": n}, {"out": 16}
        def __init__(self): super().__init__(); self.mem = [0] * (1 << n)
        def eval(self, i): self.inp = i; return {"out": self.mem[i["address"]]}
        def tick(self):
            if self.inp.get("load"): self.mem[self.inp["address"]] = self.inp["in"]
    return R

class Keyboard(Builtin):
    IN, OUT = {}, {"out": 16}
    key = 0
    def eval(self, i): return {"out": Keyboard.key}

class ROM32K(Builtin):
    IN, OUT = {"address": 15}, {"out": 16}
    program = []
    def eval(self, i):
        a = i["address"]
        return {"out": ROM32K.program[a] if a < len(ROM32K.program) else 0}

BUILTINS = {
    "Not": comb(lambda i: {"out": 1 - i["in"]}, {"in": 1}, {"out": 1}),
    "And": comb(lambda i: {"out": i["a"] & i["b"]}, {"a": 1, "b": 1}, {"out": 1}),
    "Or":  comb(lambda i: {"out": i["a"] | i["b"]}, {"a": 1, "b": 1}, {"out": 1}),
    "Mux16": comb(lambda i: {"out": i["b"] if i["sel"] else i["a"]},
                  {"a": 16, "b": 16, "sel": 1}, {"out": 16}),
    "Mux4Way16": comb(lambda i: {"out": i["abcd"[i["sel"]]]},
                      {"a": 16, "b": 16, "c": 16, "d": 16, "sel": 2}, {"out": 16}),
    "DMux4Way": comb(lambda i: {k: (i["in"] if n == i["sel"] else 0) for n, k in enumerate("abcd")},
                     {"in": 1, "sel": 2}, {"a": 1, "b": 1, "c": 1, "d": 1}),
    "ALU": comb(alu, {"x": 16, "y": 16, "zx": 1, "nx": 1, "zy": 1, "ny": 1, "f": 1, "no": 1},
                {"out": 16, "zr": 1, "ng": 1}),
    "ARegister": Reg, "DRegister": Reg, "PC": PCb,
    "RAM16K": ram(14), "Screen": ram(13), "Keyboard": Keyboard, "ROM32K": ROM32K,
}

# ---------------------------------------------------------------- HDL parsing
HDL_DIR = None
def parse_pins(s):
    out = {}
    for p in filter(None, (x.strip() for x in s.split(","))):
        m = re.fullmatch(r"(\w+)(?:\[(\d+)\])?", p)
        out[m[1]] = int(m[2] or 1)
    return out

def ref(s):
    m = re.fullmatch(r"(\w+)(?:\[(\d+)(?:\.\.(\d+))?\])?", s.strip())
    lo = None if m[2] is None else int(m[2]); hi = lo if m[3] is None else (int(m[3]) if m[3] else lo)
    return m[1], lo, hi

class Composite:
    clocked = True
    def __init__(self, name):
        src = (HDL_DIR / f"{name}.hdl").read_text()
        src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
        src = re.sub(r"//[^\n]*", "", src)
        m = re.search(r"CHIP\s+(\w+)\s*\{(.*)\}", src, re.S)
        body = m[2]
        self.IN = parse_pins(re.search(r"IN(.*?);", body, re.S)[1])
        o = re.search(r"OUT(.*?);", body, re.S)
        self.OUT = parse_pins(o[1]) if o else {}
        parts_src = body.split("PARTS:", 1)[1]
        self.parts = []
        for pm in re.finditer(r"(\w+)\s*\((.*?)\)\s*;", parts_src, re.S):
            chip = make(pm[1])
            conns = []
            for c in pm[2].split(","):
                inner, outer = c.split("=")
                conns.append((ref(inner), ref(outer)))
            self.parts.append((chip, conns))
        self.w = {}

    def _get(self, name, lo, hi):
        if name == "true": return -1 & 0xFFFF
        if name == "false": return 0
        v = self.w.get(name, 0)
        if lo is None: return v
        return (v >> lo) & ((1 << (hi - lo + 1)) - 1)

    def eval(self, inputs):
        self.w = {k: v for k, v in self.w.items() if k not in self.IN}
        self.w.update(inputs)
        for _ in range(100):
            changed = False
            for chip, conns in self.parts:
                pin_in = {}
                for (iname, ilo, ihi), (oname, olo, ohi) in conns:
                    if iname in chip.IN:
                        val = self._get(oname, olo, ohi)
                        width = chip.IN[iname]
                        if ilo is None:
                            pin_in[iname] = bits(val, width)
                        else:
                            cur = pin_in.get(iname, 0)
                            mask = ((1 << (ihi - ilo + 1)) - 1) << ilo
                            pin_in[iname] = (cur & ~mask) | ((val << ilo) & mask)
                for k, wdt in chip.IN.items(): pin_in.setdefault(k, 0)
                res = chip.eval(pin_in)
                for (iname, ilo, ihi), (oname, olo, ohi) in conns:
                    if iname in chip.OUT:
                        v = res[iname]
                        if ilo is not None: v = (v >> ilo) & ((1 << (ihi - ilo + 1)) - 1)
                        if self.w.get(oname) != v:
                            self.w[oname] = v; changed = True
            if not changed: break
        else:
            raise RuntimeError("combinational loop did not settle")
        return {k: bits(self.w.get(k, 0), n) for k, n in self.OUT.items()}

    def tick(self):
        for chip, _ in self.parts: chip.tick()

    def find(self, cls):
        for chip, _ in self.parts:
            if isinstance(chip, cls): yield chip
            if isinstance(chip, Composite): yield from chip.find(cls)

def make(name):
    return BUILTINS[name]() if name in BUILTINS else Composite(name)
