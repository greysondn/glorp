# glorp

Follow the coding standard for all code you write or change. It is not copied
here: it is imported from the standards repo (`claude_standards`,
`coding-standards/`, checked out beside this repo) so it stays in one place for
every project. Change it there, not here (ask the author first). Project-only
additions are in "Project terms" below.

@../claude_standards/coding-standards/CLAUDE.md
@../claude_standards/coding-standards/code-style.md

## Project terms

Domain terms this project allows in names, on top of the standard's lists.
They are the machines' own words, and spelling them out would make them
harder to look up.

| Term | Meaning |
|---|---|
| `apu` | audio processing unit |
| `asm` | assembly language, as in `asm_lda` |
| `cpu` | central processing unit |
| `dma` | direct memory access |
| `isa` | instruction set architecture |
| `irq` | interrupt request |
| `nmi` | non-maskable interrupt |
| `oam` | object attribute memory (sprites) |
| `pc` | program counter |
| `ppu` | picture processing unit |
| `prg` | program (NES cartridge program memory) |
| `chr` | character (NES cartridge pattern memory) |
| `ram` | random access memory |
| `rom` | read-only memory, or a cartridge image |
| `sram` | battery-backed cartridge RAM |
| `vram` | video RAM |

Mnemonics (`lda`, `sta`, `rep`) and register names (`bgp`, `ppuctrl`) are the
instruction set's and the hardware's own names. They stay as the manual
spells them, in lowercase, wherever they appear in a name.

## Notes on machines

Facts about the games and consoles themselves live in the `claude_game_notes`
repo, laid out `CONSOLE/GAME/`, with hardware notes in `CONSOLE/0 - Console/`.
Read it before tracing hardware again. Facts about this project's own design
stay here.

## Documentation

`docs/` and `mkdocs.yaml` are the documentation site, and the one place this
project is documented. When you change what
glorp does, change its page in the same commit. Its prose follows the tone
guide in the standards repo:

@../claude_standards/documentation/tone.md

Where things go: `how/` for jobs, `reference/` for the command, language,
files and limits, and `internals/` for how glorp works. Those say what is
true now: no dates, history or decisions. A reason goes in `why/`, as an
answer to "why this?", and what is not built goes in `ideas.md`. A change to
the language changes its railroad diagram. Do not start a loose document
beside them.

`mkdocs build --strict` has to pass. A new module goes in the `api` plugin's
list, which `tests/docs_test.py` checks.

A how page shows what glorp does. Where glorp cannot do a job, or the reader
would have to write a tool or a library routine to get round it, that is a
missing feature: write it down in `ideas.md` and leave the code out of the
docs.
