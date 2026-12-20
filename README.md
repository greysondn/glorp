Glorp
=====
A repointing transpiler for classic game data. Its back ends are MIPS I
(PlayStation) and the 65816 (SNES, LoROM so far).

Documentation: <https://greysondn.github.io/glorp/>

So far it knows the NES, the Super NES and the Game Boy (with the Game Boy Color):
their processors' opcode tables, cartridge headers, memory maps, hardware
registers and bank-switching boards. See [docs/machines.md](docs/machines.md).

What it is for, and how it is meant to work, is in [docs/design.md](docs/design.md);
the data files are described in [docs/data-formats.md](docs/data-formats.md).
The intermediate language, which is built for MIPS I and the 65816 (decode,
print, parse, lower, lay out and encode), is in
[docs/intermediate-language.md](docs/intermediate-language.md), and what is
still to be decided is in [docs/plan-review.md](docs/plan-review.md).
Where the work stands, the known bugs and what comes next are in
[docs/handoff.md](docs/handoff.md).

Glorp - becasue "wRECked" was taken and I'm into digestive onomatopoeia.