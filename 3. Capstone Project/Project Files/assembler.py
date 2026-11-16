"""Hack assembler (Nand to Tetris, Project 6).

Usage:  python assembler.py Prog.asm            -> writes Prog.hack next to it
        python assembler.py --symbols Prog.asm  -> also writes Prog.sym
                                                   (extra feature, K mod 3 = 0)
Author: Nishant Raghav (2501730030), ETCCNT301 Capstone, K = 30

How it works (two passes over the source):
  Pass 1: walk the cleaned lines, count instructions, and record every
          (LABEL) with the ROM address of the instruction that follows it.
  Pass 2: translate each instruction to a 16-bit binary string.
          @value  -> A-instruction: 0 + 15-bit value
          dest=comp;jump -> C-instruction: 111 a cccccc ddd jjj
          New symbols in @xxx are variables, given RAM addresses from 16 up.
"""

import sys
from pathlib import Path

# ---------------------------------------------------------------- tables
# comp field: mnemonic -> "a c1..c6" (7 bits). a=1 means use M instead of A.
COMP = {
    "0":   "0101010", "1":   "0111111", "-1":  "0111010",
    "D":   "0001100", "A":   "0110000", "M":   "1110000",
    "!D":  "0001101", "!A":  "0110001", "!M":  "1110001",
    "-D":  "0001111", "-A":  "0110011", "-M":  "1110011",
    "D+1": "0011111", "A+1": "0110111", "M+1": "1110111",
    "D-1": "0001110", "A-1": "0110010", "M-1": "1110010",
    "D+A": "0000010", "D+M": "1000010",
    "D-A": "0010011", "D-M": "1010011",
    "A-D": "0000111", "M-D": "1000111",
    "D&A": "0000000", "D&M": "1000000",
    "D|A": "0010101", "D|M": "1010101",
}

JUMP = {
    "":    "000", "JGT": "001", "JEQ": "010", "JGE": "011",
    "JLT": "100", "JNE": "101", "JLE": "110", "JMP": "111",
}

PREDEFINED = {
    "SP": 0, "LCL": 1, "ARG": 2, "THIS": 3, "THAT": 4,
    "SCREEN": 16384, "KBD": 24576,
    **{f"R{i}": i for i in range(16)},
}


class AsmError(Exception):
    pass


# ---------------------------------------------------------------- helpers
def clean(raw_lines):
    """Strip comments and all whitespace; keep (source_line_no, text)."""
    out = []
    for no, line in enumerate(raw_lines, start=1):
        line = line.split("//", 1)[0]
        line = "".join(line.split())          # Hack allows no inner spaces
        if line:
            out.append((no, line))
    return out


def dest_bits(dest):
    """d1 d2 d3 = A D M, in any order the programmer wrote them."""
    if any(ch not in "ADM" for ch in dest) or len(set(dest)) != len(dest):
        raise AsmError(f"bad dest '{dest}'")
    return "".join("1" if r in dest else "0" for r in "ADM")


def comp_bits(comp):
    if comp in COMP:
        return COMP[comp]
    # Commutative forms like A+D, M&D, A|D are accepted too.
    for op in "+&|":
        if op in comp:
            left, right = comp.split(op, 1)
            swapped = right + op + left
            if swapped in COMP:
                return COMP[swapped]
    raise AsmError(f"bad comp '{comp}'")


# ---------------------------------------------------------------- passes
def first_pass(lines, symbols):
    """Record label addresses. Returns the instruction-only line list."""
    instructions = []
    for no, text in lines:
        if text.startswith("("):
            if not text.endswith(")") or len(text) < 3:
                raise AsmError(f"line {no}: malformed label '{text}'")
            label = text[1:-1]
            if label in symbols:
                raise AsmError(f"line {no}: label '{label}' already defined")
            symbols[label] = len(instructions)
        else:
            instructions.append((no, text))
    return instructions


def second_pass(instructions, symbols):
    out = []
    next_var = 16
    for no, text in instructions:
        try:
            if text.startswith("@"):
                value = text[1:]
                if value.isdigit():
                    addr = int(value)
                else:
                    if value not in symbols:
                        symbols[value] = next_var
                        next_var += 1
                    addr = symbols[value]
                if addr > 32767:
                    raise AsmError(f"constant {addr} does not fit in 15 bits")
                out.append(format(addr, "016b"))
            else:
                dest, comp, jump = "", text, ""
                if "=" in comp:
                    dest, comp = comp.split("=", 1)
                if ";" in comp:
                    comp, jump = comp.split(";", 1)
                if jump not in JUMP:
                    raise AsmError(f"bad jump '{jump}'")
                out.append("111" + comp_bits(comp) + dest_bits(dest) + JUMP[jump])
        except AsmError as e:
            raise AsmError(f"line {no}: {e}") from None
    return out


def assemble(source_text):
    """Returns (binary lines, symbol table)."""
    symbols = dict(PREDEFINED)
    lines = clean(source_text.splitlines())
    instructions = first_pass(lines, symbols)
    return second_pass(instructions, symbols), symbols


def symbol_listing(symbols):
    """Extra feature (K mod 3 = 0): the user-defined part of the symbol table.
    Labels point into ROM, variables into RAM (address 16 and up)."""
    user = {k: v for k, v in symbols.items() if k not in PREDEFINED}
    rows = [f"{'SYMBOL':<24}{'ADDRESS':>8}"]
    rows += [f"{name:<24}{addr:>8}" for name, addr in
             sorted(user.items(), key=lambda kv: (kv[1], kv[0]))]
    return "\n".join(rows) + "\n"


def main():
    args = sys.argv[1:]
    want_symbols = "--symbols" in args
    args = [a for a in args if a != "--symbols"]
    if len(args) != 1 or not args[0].endswith(".asm"):
        sys.exit("usage: python assembler.py [--symbols] Prog.asm")
    src = Path(args[0])
    try:
        code, symbols = assemble(src.read_text())
    except AsmError as e:
        sys.exit(f"{src.name}: error: {e}")
    dst = src.with_suffix(".hack")
    # newline="\n": without it Windows writes CRLF and the file no longer
    # matches the official assembler's output byte-for-byte.
    with open(dst, "w", newline="\n") as f:
        f.write("\n".join(code) + "\n")
    print(f"{src.name} -> {dst.name} ({len(code)} instructions)")
    if want_symbols:
        sym = src.with_suffix(".sym")
        with open(sym, "w", newline="\n") as f:
            f.write(symbol_listing(symbols))
        print(f"symbol table -> {sym.name}")


if __name__ == "__main__":
    main()
