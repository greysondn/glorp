---
description: Change one instruction of a function in a Super NES copy of a NES game.
---

# Edit part of a function

This changes one instruction and leaves the rest of the function alone. Like [replacing a function](replace-function.md), it works on a Super NES copy of the game, not on the NES file. Make `translated.sfc` as that page does.

A [site](../../reference/files/patches.md#sites) is a patch that names an instruction and says what to do to it. To find the address, list the NES function with [the cycle script](profile.md), which prints one, and convert it: NES address `n` is at `0xC1C000 + (n & 0x3FFF)`.

Here a made-up function counts lives up to 9, and the site makes the compare use 20. `site.yaml`:

```yaml
meta:
    game: made up, translated
    platform: snes
    versions:
        usa:
            files:
                main: "65c4932b746c882ad58ebc64dde85f33b1949679"
patches:
    -   name: count to twenty
        site:
            address: 0xC1C026
            state: {m: 1, x: 1}
            expect: cmp
            change: load
            value: 20
```

```powershell
glorp apply site.yaml -g translated.sfc -o out_site
```

```text
applied: site: count to twenty (usa)
wrote out_site
```

`expect` is checked. With the wrong mnemonic:

```text
glorp: error: site: count to twenty: site.yaml, patches 1 (count to twenty), site: expects sbc at snes 0xc1c026, and cmp is there
```

Only the compare changed. The function still loads 9 when the compare says the count got that far, so it now counts to 19 and then drops to 9. A second site, on that `lda`, finishes the job:

```yaml
    -   name: and drop to twenty
        site:
            address: 0xC1C02A
            state: {m: 1, x: 1}
            expect: lda
            change: load
            value: 20
```
