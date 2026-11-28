"""Runs every capstone check in one go.

  python tools/run_all.py      (from the "Project Files" folder)

1. Assembles the official test programs with assembler.py and compares the
   result byte-for-byte with the official assembler's output (*.cmp.hack).
2. Assembles box/Box.asm (with the --symbols extra feature).
3. Runs the HDL checks (tools/verify_hdl.py) on hdl/CPU, Memory, Computer.
4. Renders the Hack screen while a key is held (Box.hack on Computer.hdl) -> box/Box_screen.png
"""
import subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
sys.path.insert(0, str(TOOLS))
ok = True

print("== Part B: assembler vs official output ==")
for prog, ref in [("Add", "Add"), ("Max", "Max"), ("MaxL", "Max"), ("Rect", "Rect"),
                  ("RectL", "Rect"), ("Pong", "Pong"), ("PongL", "Pong")]:
    subprocess.run([sys.executable, str(ROOT / "assembler.py"), str(ROOT / f"tests/{prog}.asm")],
                   check=True, capture_output=True)
    same = (ROOT / f"tests/{prog}.hack").read_bytes() == (ROOT / f"tests/{ref}.cmp.hack").read_bytes()
    n = len((ROOT / f"tests/{prog}.hack").read_text().split())
    print(f"{'PASS' if same else 'FAIL'} {prog+'.asm':<10} {n:>6} instructions  byte-identical to {ref}.cmp.hack")
    ok &= same

print("\n== Part C: Box.asm ==")
r = subprocess.run([sys.executable, str(ROOT / "assembler.py"), "--symbols", str(ROOT / "box/Box.asm")],
                   capture_output=True, text=True)
print(r.stdout.strip())

print("\n== Part A: HDL checks ==")
r = subprocess.run([sys.executable, str(TOOLS / "verify_hdl.py"), str(ROOT)], capture_output=True, text=True)
print(r.stdout.strip()); ok &= r.returncode == 0

# render the screen produced by Box.hack running on the HDL computer
import hdlsim
from hdlsim import Composite, ROM32K
from PIL import Image
hdlsim.HDL_DIR = ROOT / "hdl"
ROM32K.program = [int(l, 2) for l in open(ROOT / "box/Box.hack") if l.strip()]
comp = Composite("Computer")
screen = next(comp.find(hdlsim.BUILTINS["Screen"]))
comp.eval({"reset": 1}); comp.tick()
hdlsim.Keyboard.key = 75          # hold a key so the box is drawn
for _ in range(1500):
    comp.eval({"reset": 0}); comp.tick()
hdlsim.Keyboard.key = 0
img = Image.new("L", (512, 256), 255)
px = img.load()
for row in range(256):
    for w in range(32):
        v = screen.mem[row * 32 + w]
        for b in range(16):
            if v >> b & 1:
                px[w * 16 + b, row] = 0
img = img.resize((1024, 512), Image.NEAREST)
img.save(ROOT / "box/Box_screen.png")
print("\nrendered box/Box_screen.png (Hack screen while a key is held, Box.hack on Computer.hdl)")

print("\nALL CHECKS PASSED" if ok else "\nSOME CHECKS FAILED")
sys.exit(0 if ok else 1)
