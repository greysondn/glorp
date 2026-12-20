---
description: Steps for particular jobs, and which of them work on each platform.
---

# How

## Get started

- [Install glorp](install.md)
- [Use the command](apply.md): patch files, one patch at a time or a whole project.

## Get things out of a game

| Job | PlayStation | Super NES | NES | Game Boy |
| --- | --- | --- | --- | --- |
| Find the functions in a binary | No | No | No | No |
| Name a variable in the ROM | [Yes](psx/lift-variable.md) | [Yes](snes/name-variable.md) | No | No |
| Lift a variable | [Yes](psx/lift-variable.md) | [Partly](snes/lift-variable.md) | No | No |
| Lift a function | [Partly](psx/lift-function.md) | [Partly](snes/lift-function.md) | No | No |
| Lift an array | [Partly](psx/lift-array.md) | [Partly](snes/lift-array.md) | No | No |
| Lift a class with methods | [Partly](psx/lift-class.md) | [Partly](snes/lift-class.md) | No | No |

## Change a game

| Job | PlayStation | Super NES | NES | Game Boy |
| --- | --- | --- | --- | --- |
| Replace a function with your own | [Yes](psx/replace-function.md) | [Yes](snes/replace-function.md) | No | No |
| Edit part of a function | No | [Yes](snes/edit-function.md) | No | No |
| Use an annotated function | [Yes](psx/use-function.md) | [Yes](snes/use-function.md) | No | No |
| Use an annotated variable | [Yes](psx/lift-variable.md) | [Yes](snes/name-variable.md) | No | No |

## Write portable code

| Job | PlayStation | Super NES | NES | Game Boy |
| --- | --- | --- | --- | --- |
| Start a game | No | [Partly](snes/start-game.md) | No | No |
| Use the platform's data | [Yes](psx/platform-data.md) | [Partly](snes/platform-data.md) | No | No |
| Work with the stack | [Partly](psx/stack.md) | [Yes](snes/stack.md) | No | No |
| Read the joypad | [Partly](psx/joypad.md) | [Partly](snes/joypad.md) | No | No |

## Pictures, text and sound

| Job | PlayStation | Super NES | NES | Game Boy |
| --- | --- | --- | --- | --- |
| Add a picture to your code | No | No | No | No |
| Show an image | No | No | No | No |
| Draw a sprite | No | No | No | No |
| Display text | No | No | No | No |
| Play a sound | No | No | No | No |

## Debug and profile

| Job | PlayStation | Super NES | NES | Game Boy |
| --- | --- | --- | --- | --- |
| Debug code | [Partly](psx/debug.md) | [Partly](snes/debug.md) | No | No |
| Profile code | No | No | No | No |

## Change the compiler

| Job | PlayStation | Super NES | NES | Game Boy |
| --- | --- | --- | --- | --- |
| Add a lowering rule | [Yes](lowering-rules.md) | [Yes](lowering-rules.md) | No | No |
| Add a peephole optimization | No | [Partly](peephole.md) | No | No |

## Work with annotations

These are the same on every platform.

| Job | Works |
| --- | --- |
| Generate docs for what is only annotated | [Yes](annotations/docs.md) |
| Document an annotation fully | [Partly](annotations/docs.md) |
| Identify the image annotations were written for | [Yes](annotations/source-image.md) |
| Annotate the same field in several images | [Partly](annotations/multi-image.md) |

## Work on glorp

- [Change glorp](change.md)
- [Add a lowering rule](lowering-rules.md)
- [Add a peephole optimization](peephole.md)
- [Build and publish these docs](docs.md)

"Partly" means the page covers the piece that works. What is missing is under [Ideas](../ideas.md#was-a-requested-how-do-i).
