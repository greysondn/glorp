# snesai's code, in glorp

snesai's assembly, written again in glorp's intermediate form, so glorp
builds it in place of asar. Each project builds from nothing (a release of
no files, of made images) and is checked byte for byte against asar's build
of snesai's own source by `tests/glorp/examples/snesai_test.py`. The
references beside that test were made once with asar; glorp never calls it.

| Folder | snesai's source | Machine |
|---|---|---|
| `nes_sound/` | `asm/nes/apu_driver.asm` and its generated tables | SPC700 |
| `gb_sound/` | `asm/gb/apu_driver.asm` and its generated tables | SPC700 |
| `bootstrap/` | `asm/bootstrap.asm`, `asm/api.inc`, palette and font | 65816 |
| `states/` | the credits, title, menu and options states, and the mailbox (`api.glorp`) | 65816 |

Translated from snesai `477e12d`. Since then snesai has dropped asar and keeps
its source in its own `glorp/` folder, which is now the one edited. Checked
against snesai `433aecf` on 2026-12-18: the code of `bootstrap`, `gb_sound`
and `nes_sound` is the same as here (only comments differ), the bootstrap's
shipped blobs equal asar's references here, and the tables the generators
write now are the ones here. `states/` is copied from snesai `433aecf`; its
references are the blobs snesai ships, built by glorp there and checked
against asar before it went. Not copied, on purpose: the `play` state, the
`decks` state (it needs art made from a mockup that has not been checked for
where it came from) and snesai's NES Excitebike port.

## How the asm was written

- asar's defines for the zero page are variables of the map, and the offsets
  in a channel's structure are constants. The chip's registers are the
  platform's, by the manual's names in lowercase (`inidisp`, `vmadd`); the map
  gives only `dmap0`, which this code writes as one word.
- asar picks a direct (8-bit) address for a define under 0x100 and a whole
  one for a label. glorp says which: `direct(...)` and `absolute(...)`.
- Labels inside a function are strings. Anonymous labels (`-`, `+`) and
  sub-labels (`.done`) are given names: `main_on1`, `sequencer_done`.
- Each generated table is a function of the map at asar's address, so the
  driver names it.
- `if !debug` is `@env_if(env.debug != 0)` on an inline function, and the
  map's `settings` say `debug`. asar's macro is an inline function.
- The bootstrap's routines are each a function of the map, at asar's
  address, as the vectors, the API table and each other name them. Its
  `standalone` build moves them, so it has a map of its own
  (`standalone.yaml`); what both share is `shared.yaml`.
- asar tracks no data bank or direct page. Where the bootstrap relies on
  them, it says so with `asm.assume(db(0))`.
- asar writes work RAM through bank 0 in a long address (`sta.l $001E30`),
  where a name in glorp is the one address it has (`$7E1E30`). Those are
  written `long(mirror(mailbox_print_pointer, 0x00))`: the same place,
  seen through bank 0, which the 65816 checks is the same place.
- Each builds with the command (`glorp apply ... -o FOLDER`, writing
  `rom.sfc` or `ram.bin`) or a build run from Python.
