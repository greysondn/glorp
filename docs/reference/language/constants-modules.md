---
description: Choices made when building, imports, types and layouts.
---

# Constants, modules and structs

## Constants

A constant is a top-level assignment marked `@constant()`, with a name in upper case. An unmarked one is a [variable](variables-platforms.md). [Why the mark?](../../why/language-code.md#why-mark-a-constant)

```mermaid
railroad-ebnf
title "Constant"

constant = "@constant" "(" ")" newline
           name [ ":" type ] "=" ( operand | value_list ) newline ;
value_list = "[" ( operand | value_list ) ( "," ( operand | value_list ) )* [ "," ] "]" ;
```

```glorp
@constant()
TICK:UInt8 = 0x10

@constant()
DUTY = 2
```

- A constant is defined once. It may be used before it is defined, and may not be worked out of itself through others.
- It cannot be assigned to.
- A typed constant is checked where it is defined: `TICK:UInt8 = 0x1FF` is an error. In portable code it has its type, so a conversion is written, as `UInt16(TICK)`.
- In a 65816 or SPC700 operand, or in data, a constant's type has to fit the field: `imm8` of a `UInt16` constant is an error even when the value fits. MIPS I does not check this.
- An untyped constant behaves as a bare number does.
- A constant is a number, not a place. Using one where a place is wanted, as `absolute(PLAY_EXIT)`, is a warning. Name the place in the map. A constant distance past a name, as `absolute(table + STEP)`, is fine. [Why?](../../why/language-code.md#why-can-a-constant-not-be-a-place)

`Bool`, `Char`, `Str` and fixed-point constants are described on [Types](types.md).

### Constant arithmetic

Arithmetic goes wherever a number does in an operand or in data, and in a constant: `+ - * / % | ^ & << >>`, and `~` and `-` before a value, bound as Python binds them. Division rounds toward zero. A shift goes at most 64 bits.

```glorp
def poke():
    asm.lda(direct(P1 + DUTY))
    asm.lda(absolute(table + (DUTY << 1)))
```

- Arithmetic on a name that is not a constant is only adding or taking away a number.
- A constant has no parts: `low(TICK)` is an error. Work the byte out with `&` and `>>`.
- A part is of one name and a number, as `low(table + 16)`. `low(table + OFFSET)` cannot be written.
- Two typed constants give the wider type of the two.

## Modules and imports

A file is a module, named by its path. A name of another module is reached only through an import.

```mermaid
railroad-ebnf
title "Import"

import = "import" dotted_name [ alias ]
       | "from" origin "import" ( imported | "(" imported [ "," ] ")" ) ;
origin = "."+ [ dotted_name ] | dotted_name ;
imported = name [ alias ] ( "," name [ alias ] )* ;
alias = "as" name ;
dotted_name = name ( "." name )* ;
```

```glorp
import nes.apu_tables
from nes.apu_tables import PITCH_LO
from . import tables
from ..shared import voices as shared_voices
```

- After the first line, names are written `nes.apu_tables.PITCH_LO`.
- Relative imports count from the importing module's folder. One that goes above its source root is an error.
- `import *` is an error.
- A name of another module that is not imported is an error.
- An import runs nothing. Two modules may import each other, and order does not matter.
- A namespace of the map is imported as a module is: `from main import score`. A namespace and a module with one name is an error. A map name with no namespace is reached from every module with no import.
- A function or import cannot take one of the language's own words (`UInt16`, `load`, `store`, `address_of` and the rest) as its name. `as` gives an import another.
- A function that the map replaces names its body.
- A decoded function prints with an import of each namespace of the map that it names.

## @inline

`@inline` lays a function out where it is called, as an assembler macro does.

```glorp
@inline
def poke(value):
    asm.lda(imm8(value))

def start():
    poke(1)
```

- Its parameters are values known when building: numbers, constants, names and labels. They are not registers, and not arguments at run time. An addend or a part on a parameter (`value + 4`, `low(value)`) applies to the argument. A part needs a name.
- Each copy has its own labels.
- It gives back no value, and cannot take or give `Bool`, `Char` or fixed point.
- It may not call itself. It has no address, so it cannot be placed, jumped to or named in the map.

## @env_if

`@env_if(condition)` keeps a function only when the condition holds. The condition uses the project's `settings`, written `env.name`, each declared in the project with its default.

```glorp
@inline
@env_if(env.debug)
def mark():
    asm.nop()

def run():
    mark()
```

- A call to an `@inline` function that was dropped comes to nothing. A call to any other dropped function is an error.
- A plain `if` is a test at run time.
- The condition is worked out when the project is read. A build given a different value for a setting that an `@env_if` read is refused. [Why?](../../why/language-code.md#why-can-a-build-not-override-a-setting-used-by-env_if)

## Structs

`struct` is now written `class`. See [Classes](classes.md) for fields, padding and packing.
