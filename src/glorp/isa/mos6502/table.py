"""
The 6502 instruction set, as the NES's 2A03 runs it.

The 2A03 is a 6502 with the decimal mode cut out: the D flag still sets and
clears, but ADC and SBC ignore it. This table is the 151 documented opcodes.
The undocumented ones some games use are not here.

Cycles are the documented counts. A "+" means one more when an indexed
address crosses a page; a "b" is a branch, which takes one more when taken
(and a further one if it lands on another page, which the table does not
carry). BRK is listed at one byte, as assemblers write it, though the
processor reads and skips the byte after it.
"""

from glorp.isa.base import InstructionSet
from glorp.isa.m65xx import parse_table

TABLE:str = """
69 adc imm  2
65 adc dp   3
75 adc dpx  4
6D adc abs  4
7D adc absx 4+
79 adc absy 4+
61 adc indx 6
71 adc indy 5+
29 and imm  2
25 and dp   3
35 and dpx  4
2D and abs  4
3D and absx 4+
39 and absy 4+
21 and indx 6
31 and indy 5+
0A asl acc  2
06 asl dp   5
16 asl dpx  6
0E asl abs  6
1E asl absx 7
90 bcc rel  2b
B0 bcs rel  2b
F0 beq rel  2b
24 bit dp   3
2C bit abs  4
30 bmi rel  2b
D0 bne rel  2b
10 bpl rel  2b
00 brk imp  7
50 bvc rel  2b
70 bvs rel  2b
18 clc imp  2
D8 cld imp  2
58 cli imp  2
B8 clv imp  2
C9 cmp imm  2
C5 cmp dp   3
D5 cmp dpx  4
CD cmp abs  4
DD cmp absx 4+
D9 cmp absy 4+
C1 cmp indx 6
D1 cmp indy 5+
E0 cpx imm  2
E4 cpx dp   3
EC cpx abs  4
C0 cpy imm  2
C4 cpy dp   3
CC cpy abs  4
C6 dec dp   5
D6 dec dpx  6
CE dec abs  6
DE dec absx 7
CA dex imp  2
88 dey imp  2
49 eor imm  2
45 eor dp   3
55 eor dpx  4
4D eor abs  4
5D eor absx 4+
59 eor absy 4+
41 eor indx 6
51 eor indy 5+
E6 inc dp   5
F6 inc dpx  6
EE inc abs  6
FE inc absx 7
E8 inx imp  2
C8 iny imp  2
4C jmp abs  3
6C jmp ind  5
20 jsr abs  6
A9 lda imm  2
A5 lda dp   3
B5 lda dpx  4
AD lda abs  4
BD lda absx 4+
B9 lda absy 4+
A1 lda indx 6
B1 lda indy 5+
A2 ldx imm  2
A6 ldx dp   3
B6 ldx dpy  4
AE ldx abs  4
BE ldx absy 4+
A0 ldy imm  2
A4 ldy dp   3
B4 ldy dpx  4
AC ldy abs  4
BC ldy absx 4+
4A lsr acc  2
46 lsr dp   5
56 lsr dpx  6
4E lsr abs  6
5E lsr absx 7
EA nop imp  2
09 ora imm  2
05 ora dp   3
15 ora dpx  4
0D ora abs  4
1D ora absx 4+
19 ora absy 4+
01 ora indx 6
11 ora indy 5+
48 pha imp  3
08 php imp  3
68 pla imp  4
28 plp imp  4
2A rol acc  2
26 rol dp   5
36 rol dpx  6
2E rol abs  6
3E rol absx 7
6A ror acc  2
66 ror dp   5
76 ror dpx  6
6E ror abs  6
7E ror absx 7
40 rti imp  6
60 rts imp  6
E9 sbc imm  2
E5 sbc dp   3
F5 sbc dpx  4
ED sbc abs  4
FD sbc absx 4+
F9 sbc absy 4+
E1 sbc indx 6
F1 sbc indy 5+
38 sec imp  2
F8 sed imp  2
78 sei imp  2
85 sta dp   3
95 sta dpx  4
8D sta abs  4
9D sta absx 5
99 sta absy 5
81 sta indx 6
91 sta indy 6
86 stx dp   3
96 stx dpy  4
8E stx abs  4
84 sty dp   3
94 sty dpx  4
8C sty abs  4
AA tax imp  2
A8 tay imp  2
BA tsx imp  2
8A txa imp  2
9A txs imp  2
98 tya imp  2
"""
"""
The documented opcodes, one to a line. See m65xx.parse_table for the
columns.
"""

OPERATION_COUNT:int = 151
"""
How many documented opcodes the 6502 has.
"""

NMI_VECTOR:int = 0xFFFA
"""
Where the processor reads the address of its non-maskable interrupt handler.
"""

RESET_VECTOR:int = 0xFFFC
"""
Where the processor reads the address it starts running at.
"""

IRQ_VECTOR:int = 0xFFFE
"""
Where the processor reads the address of its interrupt request handler. BRK
uses it too.
"""

STACK_PAGE:int = 0x0100
"""
Where the stack lives: the second page, filled from the top down.
"""

ISA:InstructionSet = InstructionSet(
    "6502",
    parse_table(TABLE, has_cycles=True),
    [],
)
"""
The 6502's instruction set. Its illegal list is empty because the opcodes it
leaves out are not all undefined: some are the undocumented ones, and some
lock the processor up.
"""
