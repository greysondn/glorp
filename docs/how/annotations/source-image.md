---
description: Find which file a map was written for, and record it in your own.
---

# Identify the source image

A map names each file it was written for by its SHA-1, a fingerprint of the whole file, under `meta`'s `versions`. It holds no file name that has to match and none of the game's bytes.

```yaml
meta:
    platform: snes
    versions:
        usa:
            files:
                main: "0123456789abcdef0123456789abcdef01234567"
```

## Check a file against a map

```powershell
glorp list game.yaml -g usa.sfc
```

For the right file, the first line of output is the game and the release, such as `example (usa)`. For any other file:

```text
glorp: error: game.yaml is not for these files. Their SHA-1s are 7118192b279d60c539ea555293b90652ead8aaa1, and it knows the releases usa
```

## Record a file in your own map

```powershell
(Get-FileHash -Algorithm SHA1 usa.sfc).Hash
```

Paste the result under `versions`, in quotes. Upper and lower case both work.

[`glorp identify`](../../reference/command.md) prints the whole `versions` block for the files you give it.

The SHA-1 covers every byte of the file. A Super NES copy with a 512-byte copier header is therefore another file from the same copy without one. [Why is a file known by its SHA-1?](../../why/actions.md#why-is-a-file-known-by-its-sha-1)
