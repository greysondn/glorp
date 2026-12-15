Glorp
=====
A repointing transpiler for classic game data. The first back end is MIPS I
(PlayStation), and the 65816 (SNES) follows.

So far it knows the NES, the Super NES and the Game Boy (with the Game Boy Color):
their processors' opcode tables, cartridge headers, memory maps, hardware
registers and bank-switching boards. See [docs/machines.md](docs/machines.md).

What it is for, and how it is meant to work, is in [docs/design.md](docs/design.md);
the data files are described in [docs/data-formats.md](docs/data-formats.md).
The intermediate language, of which the machine level is built for MIPS I
(decode, print, parse, lay out and encode), is in
[docs/intermediate-language.md](docs/intermediate-language.md), and what is
still to be decided is in [docs/plan-review.md](docs/plan-review.md).

Glorp - becasue "wRECked" was taken and I'm into digestive onomatopoeia.