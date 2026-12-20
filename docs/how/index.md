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
| Find the functions in a binary | [Partly](psx/find-functions.md) | [Partly](snes/find-functions.md) | [Partly](nes/find-functions.md) | [Partly](gameboy/find-functions.md) |
| Name a variable in the ROM | [Yes](psx/lift-variable.md) | [Yes](snes/name-variable.md) | [Yes](nes/lift-variable.md) | [Yes](gameboy/lift-variable.md) |
| Lift a variable | [Yes](psx/lift-variable.md) | [Partly](snes/lift-variable.md) | [Partly](nes/lift-variable.md) | [Partly](gameboy/lift-variable.md) |
| Lift a function | [Partly](psx/lift-function.md) | [Partly](snes/lift-function.md) | [Partly](nes/lift-function.md) | [Partly](gameboy/lift-function.md) |
| Lift an array | [Partly](psx/lift-array.md) | [Partly](snes/lift-array.md) | [Partly](nes/lift-array.md) | [Partly](gameboy/lift-array.md) |
| Lift a class with methods | [Partly](psx/lift-class.md) | [Partly](snes/lift-class.md) | [Partly](nes/lift-class.md) | [Partly](gameboy/lift-class.md) |

## Change a game

| Job | PlayStation | Super NES | NES | Game Boy |
| --- | --- | --- | --- | --- |
| Replace a function with your own | [Yes](psx/replace-function.md) | [Yes](snes/replace-function.md) | [Partly](nes/replace-function.md) | [Partly](gameboy/edit-function.md) |
| Edit part of a function | [Partly](psx/edit-function.md) | [Yes](snes/edit-function.md) | [Partly](nes/edit-function.md) | [Partly](gameboy/edit-function.md) |
| Use an annotated function | [Yes](psx/use-function.md) | [Yes](snes/use-function.md) | No | No |
| Use an annotated variable | [Yes](psx/lift-variable.md) | [Yes](snes/name-variable.md) | No | No |

## Write portable code

| Job | PlayStation | Super NES | NES | Game Boy |
| --- | --- | --- | --- | --- |
| Start a game | [Partly](psx/start-game.md) | [Yes](snes/start-game.md) | No | No |
| Use the platform's data | [Yes](psx/platform-data.md) | [Partly](snes/platform-data.md) | No | No |
| Work with the stack | [Partly](psx/stack.md) | [Yes](snes/stack.md) | No | No |
| Read the joypad | [Partly](psx/joypad.md) | [Yes](snes/joypad.md) | No | No |

## Pictures, text and sound

| Job | PlayStation | Super NES | NES | Game Boy |
| --- | --- | --- | --- | --- |
| Add a picture to your code | [Partly](psx/picture.md) | [Partly](snes/picture.md) | No | No |
| Show an image | [Partly](psx/picture.md) | [Partly](snes/picture.md) | No | [Partly](gameboy/image.md) |
| Draw a sprite | [Partly](psx/sprite.md) | [Yes](snes/sprite.md) | No | [Partly](gameboy/image.md) |
| Display text | [Partly](psx/text.md) | [Yes](snes/text.md) | No | No |
| Play a sound | [Partly](psx/sound.md) | [Partly](snes/sound.md) | No | No |

## Debug and profile

| Job | PlayStation | Super NES | NES | Game Boy |
| --- | --- | --- | --- | --- |
| Debug code | [Partly](psx/debug.md) | [Partly](snes/debug.md) | No | [Partly](gameboy/debug.md) |
| Profile code | [Partly](psx/profile.md) | [Partly](snes/profile.md) | [Partly](nes/profile.md) | [Partly](gameboy/profile.md) |

## Change the compiler

| Job | PlayStation | Super NES | NES | Game Boy |
| --- | --- | --- | --- | --- |
| Add a lowering rule | [Yes](lowering-rules.md) | [Yes](lowering-rules.md) | No | No |
| Add a peephole optimization | No | [Partly](peephole.md) | No | No |

## Work with annotations

These are the same on every platform.

| Job | Works |
| --- | --- |
| Generate docs for what is only annotated | [Yes](annotations/docs-annotated.md) |
| Document an annotation fully | [Yes](annotations/docs-annotated.md) |
| Identify the image annotations were written for | [Yes](annotations/source-image.md) |
| Annotate the same field in several images | [Partly](annotations/multi-image.md) |

## Work on glorp

- [Change glorp](change.md)
- [Add a lowering rule](lowering-rules.md)
- [Add a peephole optimization](peephole.md)
- [Build and publish these docs](docs.md)

"Partly" means the page covers the piece that works. What is missing is under [Ideas](../ideas.md#was-a-requested-how-do-i).
