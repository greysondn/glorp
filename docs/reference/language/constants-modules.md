---
description: Choices made when building, imports, types and layouts.
---

# Constants, modules and structs

**Decided (2026-12-16, by the author), for M6c.** What asar's defines,
macros and conditionals did, so that `snesai`'s loader stub and sound
drivers can be written in the intermediate form. Constants are built (in
`glorp/constants.py`), and `@inline` and `@env_if` (in `glorp/inline.py`).
Of the types table, `Bool`, `Str` and `Char` are built, and fixed point
for constants.

- **A constant** is an assignment at the top level of a file, and its name
  is in upper case and marked: `@constant()` on its own line, then
  `TICK = 0x10`, or typed, `TICK:UInt8 = 0x10`. glorp enforces the case. An
  unmarked top-level declaration is a variable ([Roadmap](../../project/roadmap.md)). A constant is defined once, may be used
  before it is defined, and may not refer to itself through others.
- **Constant arithmetic** goes wherever a number does in an operand or in
  data, after a name too: `direct(P1 + DUTY)`, `absolute(table + (DUTY <<
  1))`. The operators are `+ - | ^ & << >>`, and `~` and `-` before a
  value, bound as Python binds them. It is worked out when building, into a number, or into a name and
  how far past it: arithmetic on a name that is not a constant is only
  adding or taking away a number. A name with one number added is the
  name's own addend, as it always was. There is no `*` yet: snesai's code
  does not need one.
- **A constant has no parts.** `low(TICK)` is an error that says to work
  the byte out with `&` and `>>`. `low(table) + 1` is an error too, as it is
  not `low(table + 1)`. A part is still only of one name and a number
  (`low(table + 16)`): `low(table + OFFSET)` cannot be written yet.
- **Arithmetic on typed constants** has the wider type of the two. Portable
  code has its constants put in as typed numbers, and its arithmetic is
  left to wrap at run time.
- **A typed constant is checked where it is defined and where it is used.**
  `TICK:UInt8 = 0x1FF` is an error. In portable code it is its type, and a
  conversion is written (`UInt16(TICK)`). At the machine level its type has to
  fit the field it goes in, so `imm8(TICK)` of a `UInt16` is an error even
  when the value fits. The 65816, the SPC700 and data check this; MIPS I
  does not yet. An untyped constant is as a bare literal is: it takes
  the type of what it is used with, and only its value is checked.
- **A constant is a number, never a place.** A place has a space and a bank,
  so it is a name in the map or in an imports file. A constant where a place
  is wanted (`absolute(PLAY_EXIT)`) is a warning, which says to name it.
  Each instruction set says which operand kinds name places (`places` in
  the contract); a constant distance past a name (`absolute(table +
  STEP)`) is no warning.
- **`@inline`** marks a function that is laid out where it is called, as a
  macro is. Its parameters are values known when building (numbers,
  constants, names, labels), not arguments at run time. Each expansion has
  its own labels. It may not call itself, has no address, and cannot be
  placed, jumped to or named in the map. It is for the machine level: at the
  portable level "inline" would mean inlining typed arguments, which is a
  decision of its own. A parameter written with an addend (`v + 4`) or a
  part (`low(v)`) takes them onto its argument; a part needs a name.
  Arguments are read as a call's are, so they are numbers, names and their
  arithmetic, not registers or labels. Each copy's labels are named
  `label@n`.
- **`@env_if(condition)`** keeps a function only when the condition holds.
  "env" is the build's execution environment: the project's `settings`, with
  the values a build is given laid over them. A setting is declared in the
  project with its default, so there is no `defined()`. A statement kept or
  dropped is a call to an `@inline @env_if(...)` function, which comes to
  nothing when dropped. A call to a function that is not inline and was
  dropped is an error. A plain `if` stays what it is in portable code: a
  test at run time. A setting is written `env.name`. The condition is
  worked out when the project is read, on the project's own settings; a
  build given another value for a setting an `env_if` read is refused, so
  that what was built is never out of step with what was chosen. Working
  the choice out again for each build is left until it is needed.

## Modules and imports

**Decided (2026-12-16, by the author), and built.** A file is a module,
and a name of another module is reached only through an import:

- `import nes.apu_tables` finds and reads that module, and its names are
  written `nes.apu_tables.PITCH_LO`. `from nes.apu_tables import PITCH_LO`
  names one, and `as` renames either. `import *` is an error.
- **Relative imports** are as Python's: `from . import tables`, `from
  ..shared import voices`. They are counted from the importing module's
  folder, and one that goes above its source root is an error.
- **A name of another module that is not imported is an error.** Nothing
  reaches across.
- **An import says what a module uses; it runs nothing.** Two modules may
  import each other, as code refers both ways, and order does not matter.
- **The map is a module too.** A namespace of the map (`main`) is imported
  as a file is: `from main import first`. A namespace of the map and a
  module of one name is an error. A name in the map with no namespace is the
  game's own and is reached from every module with no import, as Python's
  builtins are (the implementer's choice, to be confirmed).
- A function of the map whose action is `replace` names its body, as no
  body shares its full name any more.
- A module's name comes from its path, so the parser is given it, as it is
  given the main processor.
- A module may not take one of the language's own words (`UInt16`,
  `load`, `store`, `address_of` and the rest) as a name, by a function or an
  import, as a call of it could mean either. `as` gives it another.
- After imports are read, every reference is written as its full name
  (`glorp.modules`), so nothing later knows of imports. A decoded function
  is printed with an import of each namespace of the map it names.

## Types

Every type name starts with a capital (decided 2026-12-18), so that a type
used raw reads as a type and not as a function. The lower case spellings
(`u8`, `bool`, `u16f8`, `load_u16`, `store_u16`) are refused by the parser,
and the error says what to write. `load` and `store` take their type as the
first argument, raw: `load(UInt16, address)`, `store(UInt16, address, value)`.

| Type | Is | When |
|---|---|---|
| `UInt8`, `Int8`, `UInt16`, `Int16`, `UInt32`, `Int32` | integers of stated width | built |
| `Bool` | true or false: `True`, `False`; one byte, 0 or 1, where it is kept | built for constants: `True` and `False` are 1 and 0 anywhere, as in Python |
| `Str` | text. Where it is written into data it says its encoding, ASCII when not said; a terminator is written, never added | built for constants: it goes only in data of a text format. An untyped constant of text is a `Str` |
| `Char` | a `Str` of one character, whose byte is its encoding's | built for constants: a `UInt8` where a number goes |
| fixed point | a stated width and a stated count of fraction bits | built for constants: where used, a constant is its bits, a number of the type it is held in |
| `Float32`, `Float64` | for working out constants only: no target has floating point at run time, and a conversion to an integer or fixed type is written | when needed |

A fixed-point type is written as its width and its fraction bits:
`UFixed16F8` is unsigned, 16 bits, of which 8 are fraction (**decided** by the
author, 2026-12-16, and built). A literal (`1.5`) has to be
exact in its type, or be converted with the rounding said (rounding is not
built). A number with a fraction is written only in a constant, a variable's
start value, or where it meets a fixed point local. A constant of it needs
a fixed-point type; it has `+` and `-`, and other constants are their exact
values in it. `RATE:UFixed16F8 = 1.5` is `0x180` where it is used. Adding, subtracting and comparing two of one type are the
integer instructions. Another type is a written conversion. Multiplying and
dividing are named calls, as for integers.

## Structs

A class is a module-level definition, `class Name:` or `class Name(Parent):`
(`struct` was folded into it, 2026-12-19; "struct" below means a class),
with an optional doc comment first and then fields, `name:type` with an
optional `= value` and an optional doc comment right after. Fields go in the
order written, each after the one before, and the struct is the sum of their
sizes. A field's type is an integer, `Bool`, `Char` or fixed-point type, or
`Pad(bytes)`: bytes that hold nothing, which a child may put its own fields
in.

- A child starts after the whole of its parent and appends its fields.
- `@pack_into(pad)` on a field puts it in a pad of a parent, in the first
  free stretch it fits; `@pack_into(pad, offset)` puts it that many bytes in
  from where the pad was written. The size never changes. What is left of a
  pad stays a pad of the same name.
- `@reserved` on a `Pad` stops anything being packed into it.
- `@size(bytes)` on a struct is checked, never set.
- A length, offset, size or value is worked out of numbers and constants.

Built in `lexparse` (the tree, text and printer) and `glorp.structs` (the
layout); see [Roadmap](../../project/roadmap.md), for what is not built.
