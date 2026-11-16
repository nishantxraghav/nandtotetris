"""Minimal Hack CPU simulator: runs a .hack file and reports black screen pixels."""
import sys

def to16(x): return x & 0xFFFF
def signed(x): return x - 0x10000 if x & 0x8000 else x

def alu(x, y, c):
    zx, nx, zy, ny, f, no = (int(b) for b in c)
    if zx: x = 0
    if nx: x = to16(~x)
    if zy: y = 0
    if ny: y = to16(~y)
    out = to16(x + y) if f else (x & y)
    if no: out = to16(~out)
    return out

rom = [l.strip() for l in open(sys.argv[1]) if l.strip()]
ram = [0] * 32768
A = D = pc = 0
for step in range(int(sys.argv[2]) if len(sys.argv) > 2 else 100000):
    if pc >= len(rom): break
    ins = rom[pc]
    if ins[0] == "0":
        A = int(ins, 2); pc += 1; continue
    a, c, d, j = ins[3], ins[4:10], ins[10:13], ins[13:16]
    y = ram[A] if a == "1" else A
    out = alu(D, y, c)
    addr = A
    if d[2] == "1": ram[addr] = out
    if d[0] == "1": A = out
    if d[1] == "1": D = out
    s = signed(out)
    jump = (j[0] == "1" and s < 0) or (j[1] == "1" and s == 0) or (j[2] == "1" and s > 0)
    pc = A if jump else pc + 1

black = [(r, w * 16 + b) for r in range(256) for w in range(32)
         for b in range(16) if ram[16384 + r * 32 + w] >> b & 1]
rows = sorted({p[0] for p in black}); cols = sorted({p[1] for p in black})
print(f"black pixels: {len(black)}")
print(f"rows {rows[0]}..{rows[-1]} ({len(rows)}), cols {cols[0]}..{cols[-1]} ({len(cols)})")
print("solid rectangle:", len(black) == len(rows) * len(cols))
print("first word address:", min(i for i in range(16384, 24576) if ram[i]))
