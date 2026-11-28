// Box.asm - Nand to Tetris I (ETCCNT301) Capstone, Part C
// Nishant Raghav, Roll No. 2501730030, Personal number K = 30
//
// While any key is held down the box is black; when the key is released
// the same area is painted white again, so the box disappears.
//
// Box specification (derived from K = 30):
//   Starting row : row 30
//   Start address: SCREEN + 32*30 = 16384 + 960 = 17344
//   Height       : 20 rows  (rows 30 to 49)
//   Width        : 16 * ((30 mod 4) + 1) = 16 * 3 = 48 pixels = 3 words per row
//
// Each screen row is 32 words (512 pixels). Writing -1 (all 16 bits set)
// to a word turns 16 pixels black, writing 0 turns them white. For every
// row we write the chosen shade into 3 words, then move the row pointer
// down by 32 words to the next row.

(MAIN)
    // shade = 0 (white) unless a key is pressed
    @shade
    M=0
    @KBD
    D=M         // D = key code, 0 when no key is pressed
    @SETUP
    D;JEQ
    @shade
    M=-1        // key pressed: shade = -1 (black)

(SETUP)
    // addr = SCREEN + 960  (first word of row 30)
    @SCREEN
    D=A
    @960
    D=D+A
    @addr
    M=D

    // rows = 20  (rows left to paint)
    @20
    D=A
    @rows
    M=D

(ROW)
    // write the shade into the 3 words of the current row
    @shade
    D=M
    @addr
    A=M
    M=D         // word 0 : pixels 0-15
    A=A+1
    M=D         // word 1 : pixels 16-31
    A=A+1
    M=D         // word 2 : pixels 32-47

    // addr = addr + 32  (same columns, next row)
    @32
    D=A
    @addr
    M=D+M

    // rows = rows - 1 ; repeat while rows > 0
    @rows
    MD=M-1
    @ROW
    D;JGT

    // box painted: read the keyboard again (runs forever)
    @MAIN
    0;JMP
