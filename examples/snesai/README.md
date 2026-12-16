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

Translated from snesai `477e12d`. A change to snesai's source, or to the
tables `nes_sound.py` and `gb_sound.py` write, means writing the change here
too and making the reference again.

## How the asm was written

- asar's defines for the zero page and the chip's registers are variables
  of the map, and the offsets in a channel's structure are constants.
- asar picks a direct (8-bit) address for a define under 0x100 and a whole
  one for a label. glorp says which: `direct(...)` and `absolute(...)`.
- Labels inside a function are strings. Anonymous labels (`-`, `+`) and
  sub-labels (`.done`) are given names: `main_on1`, `sequencer_done`.
- Each generated table is a function of the map at asar's address, so the
  driver names it.
- `if !debug` is `@env_if(env.debug != 0)` on an inline function, and the
  map's `settings` say `debug`. asar's macro is an inline function.
- Building one needs a build run from Python, as the command refuses a
  project that makes an image.
