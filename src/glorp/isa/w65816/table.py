"""
The 65816 instruction set, as the SNES's CPU runs it.

All 256 opcodes are defined. The table has no cycle counts: on the 65816
they depend on the accumulator and index widths, on whether the direct page
register is page aligned, and on the memory speed of the address, so a
single number per opcode would mislead.

BRK, COP and WDM are listed at two bytes: on this processor the byte after
BRK and COP is a signature byte the handler can read, and WDM is reserved
with a skipped byte.
"""

from glorp.isa.base import InstructionSet
from glorp.isa.m65xx import parse_table

TABLE:str = """
00 brk imm
01 ora indx
02 cop imm
03 ora sr
04 tsb dp
05 ora dp
06 asl dp
07 ora indl
08 php imp
09 ora immm
0A asl acc
0B phd imp
0C tsb abs
0D ora abs
0E asl abs
0F ora long
10 bpl rel
11 ora indy
12 ora indd
13 ora sry
14 trb dp
15 ora dpx
16 asl dpx
17 ora indly
18 clc imp
19 ora absy
1A inc acc
1B tcs imp
1C trb abs
1D ora absx
1E asl absx
1F ora longx
20 jsr abs
21 and indx
22 jsl long
23 and sr
24 bit dp
25 and dp
26 rol dp
27 and indl
28 plp imp
29 and immm
2A rol acc
2B pld imp
2C bit abs
2D and abs
2E rol abs
2F and long
30 bmi rel
31 and indy
32 and indd
33 and sry
34 bit dpx
35 and dpx
36 rol dpx
37 and indly
38 sec imp
39 and absy
3A dec acc
3B tsc imp
3C bit absx
3D and absx
3E rol absx
3F and longx
40 rti imp
41 eor indx
42 wdm imm
43 eor sr
44 mvp blk
45 eor dp
46 lsr dp
47 eor indl
48 pha imp
49 eor immm
4A lsr acc
4B phk imp
4C jmp abs
4D eor abs
4E lsr abs
4F eor long
50 bvc rel
51 eor indy
52 eor indd
53 eor sry
54 mvn blk
55 eor dpx
56 lsr dpx
57 eor indly
58 cli imp
59 eor absy
5A phy imp
5B tcd imp
5C jml long
5D eor absx
5E lsr absx
5F eor longx
60 rts imp
61 adc indx
62 per rell
63 adc sr
64 stz dp
65 adc dp
66 ror dp
67 adc indl
68 pla imp
69 adc immm
6A ror acc
6B rtl imp
6C jmp ind
6D adc abs
6E ror abs
6F adc long
70 bvs rel
71 adc indy
72 adc indd
73 adc sry
74 stz dpx
75 adc dpx
76 ror dpx
77 adc indly
78 sei imp
79 adc absy
7A ply imp
7B tdc imp
7C jmp absix
7D adc absx
7E ror absx
7F adc longx
80 bra rel
81 sta indx
82 brl rell
83 sta sr
84 sty dp
85 sta dp
86 stx dp
87 sta indl
88 dey imp
89 bit immm
8A txa imp
8B phb imp
8C sty abs
8D sta abs
8E stx abs
8F sta long
90 bcc rel
91 sta indy
92 sta indd
93 sta sry
94 sty dpx
95 sta dpx
96 stx dpy
97 sta indly
98 tya imp
99 sta absy
9A txs imp
9B txy imp
9C stz abs
9D sta absx
9E stz absx
9F sta longx
A0 ldy immx
A1 lda indx
A2 ldx immx
A3 lda sr
A4 ldy dp
A5 lda dp
A6 ldx dp
A7 lda indl
A8 tay imp
A9 lda immm
AA tax imp
AB plb imp
AC ldy abs
AD lda abs
AE ldx abs
AF lda long
B0 bcs rel
B1 lda indy
B2 lda indd
B3 lda sry
B4 ldy dpx
B5 lda dpx
B6 ldx dpy
B7 lda indly
B8 clv imp
B9 lda absy
BA tsx imp
BB tyx imp
BC ldy absx
BD lda absx
BE ldx absy
BF lda longx
C0 cpy immx
C1 cmp indx
C2 rep imm
C3 cmp sr
C4 cpy dp
C5 cmp dp
C6 dec dp
C7 cmp indl
C8 iny imp
C9 cmp immm
CA dex imp
CB wai imp
CC cpy abs
CD cmp abs
CE dec abs
CF cmp long
D0 bne rel
D1 cmp indy
D2 cmp indd
D3 cmp sry
D4 pei indd
D5 cmp dpx
D6 dec dpx
D7 cmp indly
D8 cld imp
D9 cmp absy
DA phx imp
DB stp imp
DC jml absil
DD cmp absx
DE dec absx
DF cmp longx
E0 cpx immx
E1 sbc indx
E2 sep imm
E3 sbc sr
E4 cpx dp
E5 sbc dp
E6 inc dp
E7 sbc indl
E8 inx imp
E9 sbc immm
EA nop imp
EB xba imp
EC cpx abs
ED sbc abs
EE inc abs
EF sbc long
F0 beq rel
F1 sbc indy
F2 sbc indd
F3 sbc sry
F4 pea abs
F5 sbc dpx
F6 inc dpx
F7 sbc indly
F8 sed imp
F9 sbc absy
FA plx imp
FB xce imp
FC jsr absix
FD sbc absx
FE inc absx
FF sbc longx
"""
"""
Every opcode, one to a line. See m65xx.parse_table for the columns.
"""

NATIVE_COP_VECTOR:int = 0xFFE4
"""
Native mode: where the COP handler's address is read from.
"""

NATIVE_BRK_VECTOR:int = 0xFFE6
"""
Native mode: where the BRK handler's address is read from.
"""

NATIVE_ABORT_VECTOR:int = 0xFFE8
"""
Native mode: where the abort handler's address is read from.
"""

NATIVE_NMI_VECTOR:int = 0xFFEA
"""
Native mode: where the non-maskable interrupt handler's address is read
from.
"""

NATIVE_IRQ_VECTOR:int = 0xFFEE
"""
Native mode: where the interrupt request handler's address is read from.
"""

EMULATION_COP_VECTOR:int = 0xFFF4
"""
Emulation mode: where the COP handler's address is read from.
"""

EMULATION_ABORT_VECTOR:int = 0xFFF8
"""
Emulation mode: where the abort handler's address is read from.
"""

EMULATION_NMI_VECTOR:int = 0xFFFA
"""
Emulation mode: where the non-maskable interrupt handler's address is read
from.
"""

EMULATION_RESET_VECTOR:int = 0xFFFC
"""
Where the processor starts: it always resets into emulation mode.
"""

EMULATION_IRQ_VECTOR:int = 0xFFFE
"""
Emulation mode: where the interrupt request handler's address is read from.
BRK shares it.
"""

ISA:InstructionSet = InstructionSet(
    "65816",
    parse_table(TABLE, has_cycles=False),
    [],
)
"""
The 65816's instruction set. It leaves no opcode undefined.
"""
