# The language: what is wanted next

Written 2026-12-17 from the author's list. Checked against the code on
2026-12-19, by building small made-up programs and searching the source:
"What is left" is the one list of what is missing, and the sections after it
say what was wanted, what the author ruled and how it was built. Where the
author has ruled, it says **Decided**; the rest is **Proposed** or **Open**,
in the words the other pages use (see `docs/intermediate-language.md`, "The
portable level, first version").

## What is left

Keep this list, and not the sections, up to date. A build that meets one of
these refuses it, mostly by name. Portable code was tried on MIPS I, on the
trace; where something is said of the 65816 it was tried or read there.

### Portable code

- **Loops.** Built (2026-12-19): `for (start; condition; step):`,
  `do while (condition):`, and `match`/`case` (below).
  `while True` is refused (a condition is a comparison). `break`,
  `continue`, `+=` and its like, and `do ... while`, are not wanted, by
  design, and are no part of this list.
- **Loop forms (built 2026-12-19, for the author to review).**
  - `for (start; condition; step):` reads as the start, then a `while`
    whose block ends in the step. Start and step are one assignment or call,
    each may be left out (`for (; (n < 4);):`), the start may declare
    (`for (i:UInt8 = 0; (i < 10); i = i + 1):`), and the condition is in the
    parentheses the header already has. There is no `ASTFor`: the printer
    shows the two statements, as `elif` is shown as nested ifs.
  - `do while (condition):` is the bottom-tested loop. The block runs once
    at least, then goes round while the condition holds. The author chose
    the spelling: it is a `while` header with a `do` before it, so the
    condition is read, wrapped and checked as a `while`'s. It is an
    `ASTDoWhile`, a kind of `ASTWhile`, so each pass that knows a `while`
    knows it. Lowering is the while's, without the jump in to the test. `do`
    is a reserved word now.
  - `match (subject):` with `case 1, 2:` and `case _:` reads as an `if`
    with an `elif` for each case, `==` against each value joined by `or`,
    tried in order with the first that holds done alone, and no falling
    through. `case _:` is the `else`, last, and there has to be a case before
    it. The subject is tested once for each case, so it has to be a name, an
    element or a field, not a call: give a call's result to a variable first.
    Values are any expression, so they are as the checker takes `==`.
    Cases nest like `elif`s and so share their depth limit of 64.
  - `if`, `elif` and `else` are as they were, with the condition in
    parentheses, and `elif` is the spelling (not `elsif`).
- **`Bool`, `Char` and fixed point** work for scalar locals, parameters and
  results (`intermediate-language.md`), and not yet elsewhere: an array
  element or a variable is given its integer, so `v + 1` on a fixed point
  variable adds one of its smallest steps. `@inline` functions and references
  do not take them. Fixed point cannot be multiplied or divided by fixed
  point.

### Structs and classes

- A class by value in a field or an array, so no local array of them; copying
  one with an array of classes inside. (As a local, parameter or result it
  works: `intermediate-language.md`, "Classes by value".)
- A constant worked out of a field's offset (`N = Pair.y + 1`), the `Offset`
  class that is to replace the offset forms, and declared statics.
- `@inline` that gives a value (refused: a call is laid out as statements).
- A method called on a class held in a struct field, or on an element of an
  array of classes declared in source (an array in the map works).
- A method bound to an existing translated routine, and calling conventions:
  the functions made take the compiler's own.
- Method placement on the 65816 was tried for one method in one bank; other
  banks were not.

### Pointers

- In a struct field or a variable; a pointer to an array.
- `p[i]`, `p - q`, and stepping a pointer to a struct.
- A local array of pointers.
- Lowered and run on the trace on the 65816 and MIPS I; raised on neither.
  Raising needs two things the raiser lacks: the decoder does not name a
  direct page operand (so `lda [ptr],y` has no `ptr` to give a `*`), and the
  raiser is told only how many bits a variable has, never what it points at.
  Both are plumbing, not design; nothing is raised as a guess in the meantime.

### Charsets

- Lowered when building (a character is its byte, a text its bytes), on every
  processor, since it is worked out before any is chosen.
- Not raised: a byte in a machine's code does not say it is a character, and
  which charset it is of is nothing the bytes hold. It could be raised only
  where the map says a variable or table is `Text`; that is not built.

### Arrays and text

- An array result (ruled: nothing to build until use shows what is wanted).
- A whole constant array given to a function, by value or by `&`.
- `data(...)` is ruled to go. Nothing written in the library uses it now (the
  NES runtime's header, vectors and tables are `@constant()` arrays, built to
  the same bytes), and it stays only as what a lifted function prints for
  bytes it cannot read, and as the tree's form of an array. Two things an
  array cannot say yet keep it so: a range of the original image
  (`source(0x100, 0x110)`), and an address plus a number as an element
  (`game.table + 8`). Removing it from what the parser reads waits for those.

### Machine level

- Lifting loop shapes to `do while` where a function has one (the decoder
  gives a `while` at the machine level only).
- A compare that is not directly before its branch, and signed relations.
- A label inside an `if` or `while` in portable code, and the short `bra` for
  a portable `goto`.
- Assembly is not to be mixed into a portable body on the 65816 (the author,
  2026-12-19): what has no portable meaning is a machine level function that
  portable code calls, and the platform starts the machine for a `Main` (below).

### Larger pieces, not started

- Everything a class, and overloading (section 7). This comes first: it
  changes what a type is.
- One name for what is the same on every machine (section 5).
- Optimization (section 6).
- The documentation generator (section 2), and doc comments on map entries.
- A map for each platform ("Variables, maps and platforms"). The SNES's
  vectors, registers, register bits and RAM ranges are built (2026-12-19), and
  the registers, bits and RAM ranges of the NES, the Game Boy, the PlayStation
  and the SNES's sound processor. Their entries (a `Main`) are not.
- Bringing the data format hints up to the types (section 0).

**For the author to review:** the spellings and rulings I made while
building, which were marked "not decided" or not discussed: `Pointer[T]`,
`to_pointer(T, a)` (not `pointer`, a name in use) and stepping by element
size; the charset class (`CHARS` and `CODES` statics, a capitalised data
format naming it, `Text("A")` as the lookup); the branch condition spellings
(`flags.zero`, `not flags.carry`, `reg.a == reg.b`, `reg.a >= imm8(5)`),
unsigned compares only, `>` and `<=` made by a constant one more or two
branches; and the machine-level `while` as a top-tested loop. Each is in its
section, and each is cheap to change now.
The sections on variables and typed text each list rules of their own to
review.

## 0. Types start with a capital

**Decided (the author, 2026-12-18). Built 2026-12-18, except the
longer names (below).** Every type
name starts with a capital, including the ones that are hints to the
compiler, so that a type used raw reads as a type (a typed initializer) and
not as a magic function. A breaking change, taken at once: the lowercase
spelling stops being a type and says what it is now.

**Proposed spellings** (the author to rule on each):

| Now | Proposed |
|---|---|
| `u8` `s8` `u16` `s16` `u32` `s32` | `UInt8` `Int8` `UInt16` `Int16` `UInt32` `Int32` |
| `u16f8` (fixed point) | `UFixed16F8` |
| `bool` `str` `char` | `Bool` `Str` `Char` |
| `f32` `f64` | `Float32` `Float64` |
| struct names, `pad(n)` (see 3) | `Channel`, `Pad(n)` |

**Decided (the author, 2026-12-18).**

- Types and constants colliding in spelling (`UInt8` against `TICK`) is a known
  flaw of the scheme with no elegant fix. Let them collide for now. Longer
  type names (`Uint8`, `Int16`) are wanted eventually: a deferred todo, to be
  done when the types are settled. (Done 2026-12-19, as `UInt8`, section 7.)
- Syntax is only convention; hard checks are opt-in. So a `@constant()`
  decorator is added (like `@inline`): the compiler then checks the
  constant behaviour at compile time (all upper case, a value known at
  compile time, never assigned). Without it nothing is checked.
- A call with a type in its name makes two ways to do one task, so it goes.
  The type becomes an argument, passed raw: `load(UInt16, address)`,
  `store(UInt16, address, value)`, `load(UInt32, address)`.
- Data format hints (`"uint"`, `"ascii"`, YAML `format:`) stay as they are
  for now. When the types are settled they are brought up to match: deferred.

**Built:** the capitalised types, `load(T, ...)` and `store(T, ...)`, and
`Pad(n)`. A lower case spelling is refused with "now written ...". `load` and
`store` keep their type on the call (`ASTFunctionCall.type`), apart from the
arguments. `Float32` and `Float64` are not types in the code (nothing used them).

**`@constant()` built (2026-12-18).** The author's ruling: an upper case name
is only a convention, and `@constant()` is the explicit marker that opts in to
compile time checking that the thing really is a constant. It goes alone on the
line above a top level assignment, is kept on the node (`ASTConstant.marked`)
and printed back, and is not part of `meaning()`. A marked constant is refused
if its name is not all upper case, if its value cannot be worked out, or if it
is assigned to. Since variables are declared in source (2026-12-19), an
unmarked top level declaration is a variable and only a marked one is a
constant. A static in a class is still a constant with no mark.

## 1. Doc comments

**Built for `.glorp` files**, on a module, a function, a struct, a field and a
class. Map entries (YAML) and the generator are deferred by the author. What
is built:

- The lexer reads `"""..."""` as one `DOC` token, over lines, raw: no
  escapes, so a backslash is an error, and it closes at the first three
  quotes. A single quoted string is still one line.
- The parser takes it as the module's doc if it is the first thing in the
  file (once, before imports), or as a function's if it is the first thing
  in the body, and refuses it anywhere else, in an `if` or `while` too.
  A function of only a doc comment has an empty body.
- The tree keeps it in `doc` on `AST` and `ASTFunctionDef` (`set_doc`),
  cleaned: dedented as Python's `inspect.cleandoc` does, blank lines at
  the ends dropped, no space at a line's end, nothing left is an error,
  and it may not hold three quotes together, a backslash or a character the
  lexer refuses. **It is not part of `meaning()`**: a change to a doc
  comment changes no code.
- The printer writes one layout, whatever the source had: the quotes each
  on a line of their own, the text between, indented as the body is, blank
  lines empty. A module's is followed by a blank line.
- Lowering (MIPS I and 65816) and translation carry a function's doc to the
  function they make. Inlining changes a function in place, so it keeps its
  own; an inline function's doc is dropped with it.

The wanted text:

**Wanted.** Triple quoted doc comments, as in Python, with one right way.

- A doc comment is a `"""..."""` string that is the first statement of a
  module, function, struct or class. `#` stays for ordinary comments, which
  are dropped.
- The parser keeps the string on the node, instead of throwing it away.
  The printer writes it back where it was, so a file round trips.
- One layout inside it: a summary line, a blank line, a description, then
  `Args:`, `Returns:`, `Raises:` in that order. The coding standard
  (`claude_standards/coding-standards`) uses the same layout for Python, so
  one habit serves both.
- **Open:** what a doc comment on a map entry (a variable, a `site`) looks
  like, since those are in YAML and not in the language.

## 2. A documentation generator

**Wanted.** From the doc comments to a standard format other tools can read.
The format is not chosen.

- **Proposed:** the generator first builds one neutral model (JSON: symbols,
  signatures, doc text, and what glorp alone knows: addresses, sizes, which
  names a routine reads and writes, which map entry holds it), then renders
  Markdown from the model. Another format is then another renderer, not
  another pass over the source.
- Depends on 1.
- **Open:** which external format, if any, is worth a renderer. Nothing is
  assumed.

## 3. Structs

**`struct` is gone (the author, 2026-12-19):** there is one word, `class`, and
a class may have no methods. Fields are written as before. What this section
and section 4 say of a struct holds for a class.

**Wanted.** Structs whose data fields go in the order of the definition.

- A field's offset is the sum of the sizes of the fields before it. There is
  no padding that the author did not write.
- A struct gives `SIZE` and an offset for each field, usable in a machine
  operand (`direct(P1 + Player.speed)`), so hand-written offsets go. A struct
  describes RAM, ROM tables, or both: the map says where one is placed.

### Built (2026-12-18)

The language reads, prints and lays out structs as written below, with the
types capitalised (`UInt8`, section 0, built).
`struct` is a word of its own. Decorators: `@size(n)` on a struct,
`@pack_into(pad)` or `@pack_into(pad, offset)` and `@reserved` on a field.
Parsed into `ASTStruct` and `ASTField` (`AST.structs`), printed in one
layout after the constants, and laid out by `glorp.structs`:
`layouts(structs, constants)` gives each struct's size, fields and free pad
pieces; `offsets(layout)` names `Channel.duty`; `initial(layout, order)` makes
the bytes it starts as.

Rules as built: an offset is measured from where the pad was written, not
from what is left of it; with no offset a field goes in the first free stretch
of the pad it fits; what is left stays a pad of the same name, perhaps in
several pieces; a struct packs only into its parents' pads, never its own;
every name in a struct and its parents is different; a pad is at least one
byte; a default is checked against the type's range; `@size` is checked,
not set.

**Built (2026-12-18, later):** struct names are bound like constants and
functions (`modules.py`: imported by name or through the module), and each
struct gives constants of its own, put in as numbers where they are used:
`Channel.duty`, where a field is from the start of an instance
(`asm.mov(direct_x(Channel.duty), ...)`, `direct(P1 + Channel.duty)`), and
`Channel.SIZE`, how many bytes an instance is. A child's fields count after
its parent's whole size (`Voice.pitch`). A struct's pad lengths and sizes may
name constants, also imported ones. A struct's own constants are not
reported as unused, may not be assigned to, and are a warning if used as a
place, as any constant is.

**Built (instance form):** a map variable may say `type: driver::Channel`, or
`driver::Channel[3]`; its length must be the struct's size times the lengths,
and `game.my_channel.duty` in a machine operand is the variable's address with
the field's offset added (an addend). Portable code reads and writes fields
too, of an instance, of an element of an array, and through `&` or a pointer.
The map's `type` is checked only when a build reads source.

**Fields** may be another struct's type, an array, or an array of arrays
(`main:Voice`, `backing:Voice[2]`, `table:UInt8[4]`), imported from another
module or not. Layout takes the size times the lengths, and the starting bytes
come from the held struct's own defaults. A struct that holds itself, directly
or through others, is refused with the chain. There are no bit fields.

### Instance and static members (the author, 2026-12-18)

**Ruled:** `@static` decorates anything that belongs to the type itself, and
nothing else is how it is done. Exactly one way. A member with no `@static`
belongs to each instance.

| Member | Written | Reached as | Is |
|---|---|---|---|
| Field | `duty:UInt8 = 0` | `my_channel.duty`, an address, or `Channel.duty`, the offset | storage in each instance |
| Static constant | `@static` then `DEFAULT_DUTY = 4` | `Channel.DEFAULT_DUTY` | one number, worked out when building |
| Static function | `@static` then a `def`, no `self` | `Channel.reset(x)` | a plain function with the type's name in front |
| Method | a `def` with `self` first, no `@static` | `my_channel.reset()` | sugar for `reset(my_channel)` (section 4) |
| Size | automatic | `Channel.SIZE` | built in, as if `@static` (built) |

- Case is no longer what says static: a constant's upper case is still the
  rule for what a constant is called, but in a struct body it needs
  `@static` too, and a bare upper-case assignment there is an error.
- Static storage (a counter shared by every instance) is **not** a thing:
  storage belongs in the map, as everywhere else in the language. Statics
  are constants and functions only.
- An instance may reach a static (`my_channel.DEFAULT_DUTY`), as in Python;
  it is the same number, worked out when building.
- **Built:** `@static` constants in a struct body (`@static` on its own line,
  then `NAME = value` or `NAME:type = value`), reached as `Channel.NAME`
  and worked out like any constant, of numbers and other constants (not of
  field offsets, which wait on constants). A bare upper-case assignment in
  a struct is an error that says to use `@static`. Printed after the fields.
- `@static def` in a class is built: no `self`, called `Class.reset(x)` or on an instance, laid out where it is called.
- **Open:** whether a static constant may name the struct's own field
  offsets; whether a plain struct may have static functions (probably
  not: a struct has no methods, 4).

### What a real user found wanting (snesai, 2026-12-18)

The NES and Game Boy sound drivers' channel records became structs with no
change to the built bytes. The Mario physics block (44 bytes at
`engine_physics`) did **not** fit: it is nine tables of seven or so bytes each,
read as `engine_physics + 31` (a table's start plus an index) and indexed by Y.
Naming it needed arrays, which are built now; not checked whether snesai has
moved it over.

### Iterated form (the author, 2026-12-18)

```
struct Channel:
    """One sound channel."""
    duty:UInt8 = 0
    """Pulse width."""
    spare:Pad(1)

struct NoiseChannel(Channel):
    @pack_into(spare)
    mode:UInt8
```

- Fields are written `name:Type = value`, each optionally followed by a doc
  comment. A struct takes a parent in brackets and a doc comment first.
- Padding is a field of type `Pad(n)`, measured in bytes. `@size(n)` only
  asserts the total.
- A child's fields are appended after the parent's whole size, unless
  decorated. `@pack_into(pad)` puts the field in the named pad of a parent
  (names resolve up the chain), packing from its start in written order;
  what is left stays a pad of the same name; too big is an error; the size
  never changes. `@pack_into(pad, offset)` starts `offset` bytes into the
  pad and must land wholly inside it. Fields always win over a pad: it
  shrinks, splits or disappears.
- This replaces the `mode:UInt8 in spare` form that was proposed before.
- The type lives in the `.glorp` file; a map variable says
  `type: driver::Channel`, and its length is derived or checked.
- There is one padding type, `Pad(n)`. Bytes that nothing may be packed into
  (hardware, original code) are a `Pad(n)` with the `@reserved` decorator:
  `@pack_into` on it is refused. Without the decorator nothing is checked.
  There is no `Reserved(n)` type; if it is wanted later it is sugar for
  `@reserved` plus `Pad(n)`. (The author, 2026-12-18.)

## 4. Classes

**Wanted.** A class is a struct that can have methods.

**Decided (the author, 2026-12-17).**

- A class has the struct's syntax. A method is sugar: `x.foo(a, b)` is
  `foo(x, a, b)`, and the rename of `self` is invisible to the person
  writing it.
- **Single inheritance.** (Not none, and not several.) *Replaced on
  2026-12-18: see "Multiple inheritance" below.*
- **Type compatibility is pure:** a child can stand wherever its parent is
  wanted, so a child cannot delete a parent's field, and a parent's fields
  come first, in the parent's order, so a parent's offsets hold in the child.
- **`super` is automatic** unless a field or method is overridden: a child
  has its parent's fields and methods without saying so, and writes only what
  it changes.

**Decided (the author, 2026-12-18).** These replace the first bullet above
where they differ.

- **`class` is its own keyword**, next to `struct`. A struct has no methods.
- **Inheritance runs one way:** a class may inherit from a struct (and from
  a class); a struct may not inherit from a class.
- **`self` is written, not hidden.** A method is declared
  `def foo(self, bar, baz)`, with optional type hints. The first parameter is
  the name the instance is bound to, and `self` is the standard name. The
  call `x.foo(a, b)` is still `foo(x, a, b)`; what changed is that the
  method's own text names its first parameter. (This replaces "the rename
  of `self` is invisible".)
- **The actual type decides, and the build works it out** (the author,
  2026-12-18; see "Which method runs" below). There are no virtual calls
  in the language. Every instance is a map variable with a declared type, so
  the real type is known wherever the build can trace it.
- **Not wanted:** closures, garbage collection, reflection.
- **Allocation:** nothing at run time for now. The author expects a `new`
  may come later, on the stack or elsewhere; it is not designed.
- **Why now:** literals (section 1's neighbour on the running list) want
  non-standard types, such as a text type that owns its charset. Classes
  are what declares such a type.

**Open, to be worked out.**

- `docs/design.md` ("Wanted: an object-oriented face on the new code") says
  where classes sit relative to translated routines: they wrap them, and
  never replace a translated routine by re-deriving a quirk. That rule stays.

### Which method runs, `Super`, conventions (the author, 2026-12-18)

**Decided.**

- **Calling convention (settled 2026-12-18; this replaces the first version
  of this bullet).** The compiler has unilateral authority over our own code:
  it picks where `self` and the arguments live and makes every caller agree,
  so nothing is declared. For code we do not own, the map says how to call
  it, as one fact on that routine's entry (per binary). The compiler resolves
  a mixed call transparently, with an adapter at a boundary only if the two
  conventions differ and it cannot simply use the hook's. A child inherits its
  parent's; a method bound to an existing translated routine takes that
  routine's. **Not checked:** whether the map has a place for this today.
- **An override cannot change the convention, the parameters or their types,
  or the result.** Only the code differs. Other parameter types add an overload
  and are no override (built 2026-12-19, section 7).
- **`Super` is a reserved class name.** `Super.foo(self, ...)` calls the
  next class's `foo` in the order below; `self` is passed explicitly. It
  means nothing at run time. If nothing later in the order has a `foo` (a
  struct has no methods), it is an error. (Not `super()`.)
- **The actual type decides which method runs**, not the static type of the
  expression. The meaning is one meaning whether the method is inlined or
  not. The compiler gets there by the cheapest route that works:
  1. inlined: the caller's type is known, so the right body goes in;
  2. not inlined, one concrete type ever passed: the call goes straight to it;
  3. not inlined, several concrete types passed: the routine is cloned once
     per type, each clone calling that type's overrides. This costs code
     size, so the compiler decides whether it is worth it;
  4. the type cannot be traced (a loop over a mixed array indexed by Y, an
     address computed at run time or handed in by translated code): **a build
     error** that says the type of the value is unknown there, so the user
     declares it or asks for a tag. Never a silent jump table.
- A run-time choice, when a case truly needs one, is a separate and visible
  feature that costs what it costs. It is not designed.

### Multiple inheritance (the author, 2026-12-18)

**Decided.**

- `class Child(A, B)` is allowed. The order is **Python's**: Child, then A,
  then B, so **A wins** where both define a method. For a longer graph the
  order is Python's C3 linearization; an order that cannot be made
  consistent is a build error.
- **`Super` is cooperative, as in Python:** it means the next class after the
  current one in the **actual type's** order, not the class's own parent.
  With the actual type deciding (above), this is settled per concrete type
  when the build inlines or clones, so it costs nothing at run time. If A and
  B both call `Super.foo` in a diamond, the shared ancestor's `foo` runs
  once.
- Methods that A and B both define must agree on parameters, types and
  calling convention, or it is an error.
- Types are still not dynamic. This is a static type system written in
  Python's shape, which the author finds odd. The syntax promises Python's
  looks and not Python's run-time meaning; the errors should say so where
  the two differ.

- **Fields (decided, 2026-12-18):** the first data parent keeps today's rule
  (its offsets hold in the child). A later data parent is placed after it,
  and converting a child to that parent adds the parent's offset to the
  address, at build time. A method is never rewritten for an offset: the
  call passes the parent part's address.

- **Diamonds with fields (decided, 2026-12-18):** nothing special. The
  parents are packed in order, so a shared ancestor's fields appear once per
  path (two copies), and a conflict is settled by the order, A before B.
  Consequence, accepted: code of the shared ancestor that runs once (through
  `Super`) works on one of the two copies, so the other is not touched by it.

### Built (2026-12-18)

Syntax (`class`, bases, `self`, `@static`), layout (a later base after the
first, a clashing name written `Base.name`, a struct may not inherit a
class) and C3 order with signature agreement.

**A method is a function.** `x.foo(a)` is `foo(&x, a)` (`src/glorp/classes.py`):
the function is the method made for the actual type of `x`, which is the
declared type of a map variable, of an element of a map array, of `self`, or
of a parameter the function was made for. It takes the instance by reference
as `self`; `self.f` is that type's field by its name there. `Super.m(self,
...)` is the next class's `m` in that type's order. One function is made for
each (type, class the method is written in, method), and one for each set of
types a function taking a class is given; they are named for them
(`Loud_Voice_level`, `show_Loud`). A static function is `Class_name`, called
`Class.name(x)` or on an instance.

**Placed in free space.** A function that no patch binds and that a bound
one calls (by any route, so every made function) is placed in free space,
callees before callers, at the far end of a stretch so that a function
written over another can still grow after it (`patcher._place_new`). Its name
is bound to where it went before what calls it is laid out. This is the
allocation translated routines use (`_check_room_at`, the grade of space).

**Structs in portable code.** A parameter may be `v:&Voice` for a struct or a
class: `v.f`, `v.table[i]`, `v.sub.f` read and write through the address;
`&phys`, `&voices[i]` and `&v` are given. A reference to a struct is checked
for the struct (the same one, as written in full).

What is not built of classes is in "What is left". A function **bound to an
address** that takes a class and calls a method on it is a build error ("the
type of v is not known here"), as it is one function for every type.

### Variables, maps and platforms (the author, 2026-12-18)

Written down as they were agreed, a nibble at a time. Source variables are
and annotations are built (below); the platform map is not.

**Decided.**

- A variable **we own** is declared in source and its address is chosen at
  build time. It does not go in a map.
- A variable **we do not own** stays in a map: the map is where the original's
  facts are kept.
- **A platform needs a map of its own** (the SNES, for example): its
  registers, RAM ranges, vectors and the like are facts about a machine we do
  not own.
- Fixed addresses belong to the platform map and must be **writable**. The
  author thinks today they are implied to be read-only and need an
  `overwrite` flag. For platform vectors there should be a special set in the
  map that permits injecting a hook address. **Not checked:** whether this
  exists today; the author believes it does not.
- Distinct RAM ranges are needed (zero page and the like). The author and
  the assistant may not agree on how they are structured; that is open.
  **Preferred way to hint a range:** a decorator on the thing, like a tag on
  a Python method. The same mechanism carries any metadata that matters in
  some places and not others.

**Own code needs no address: built 2026-12-19.** Free space and a placer were
already there; the last fixed address a program of its own had to name was
where the processor enters it. A `vector:` patch (data-formats.md, "Vectors")
points an interrupt vector at a body, which is placed in free space the vector
reaches, ends in `rti`, and cannot be called. A made image that owns its
vectors needs the map for free space only, then, apart from the registers and
RAM it names (the platform map, not built). Placed code is always called by
`jsl`; calling by `jsr` where both are in one bank is not done.

**The SNES's registers are the platform's: built 2026-12-19.** Every program
for the SNES may name the picture chip's, the sound ports', the work RAM
port's, the CPU's and each DMA channel's registers without a map: by the
manual's name in lowercase (`inidisp`, `bg1hofs`, `mdmaen`, `dmap0`), one
byte each, and the wider ones also by their stem as one word (`vmadd` is
`vmaddl` and `vmaddh`, `joy1`, `a1t0`, `das0`; `wmadd` and `mpy` are three
bytes). The map is surer than the platform: a register whose name or place a
variable or function of the map uses is left out, so a map may give one
another width (snesai's `dmap0` is the control byte and the register it goes
to, as one word).

**The SNES's RAM ranges and register bits: built 2026-12-19.** The machine's
work RAM is of kinds, which a variable asks for by annotation, as before
(`x:Annotated(UInt8, "zero_page")`): `zero_page` (the first 256 bytes, which the
direct page at zero reaches by an 8 bit address), `stack_page` (0x0100 to
0x01FF, where emulation mode keeps the stack), `low_ram` (the first 8 KB, which
every system bank shows, so a 16 bit address reaches it whatever the data bank
is) and `wram` (all 128 KB). A range gives every word of the kinds it is in, so
a variable that asks for `low_ram` may land in the zero page. These are facts
of the machine, and the map still says what is free: a variable is put in the
part of a range that a `ram: true` stretch covers, and is refused when that is
nothing. A map's own annotated array is still a range of its own, wholly. Where
two kinds of range cover the same bytes no two variables share one. The bits of
the registers are constants in a module of the library, `snes.bits`
(`from snes.bits import NMITIMEN_NMI`), named for the register, an underscore
and the bit; the joypad's buttons are `JOY_A` and the rest, and the DMA
channels' bits `DMA_CHANNEL_0` to `_7`. A project includes
`glorp:snes/map.yaml` to have them and `SnesEntry`.

**Battery RAM and the stack: built 2026-12-19.** `sram` is a kind of range too:
where the layout shows the cartridge's battery RAM, which is 8 KB at 0x6000 of
each bank 0x20 to 0x3F on HiROM and 32 KB at 0x0000 of each bank 0x70 to 0x7D
on LoROM. How much a cartridge has, and so how much is free, is the map's to
say, as with all RAM; a variable is put in one window, so is at most 8 KB or
32 KB. A program that has a `Main` has the stack: the top of the first 8 KB,
`stack_size` bytes of it (a setting, 0x200 unless it says), is taken out of
the free RAM, so no variable is put in it. The platform starts the machine:
the reset vector of a `Main` enters `snes.entry.start_up`, which goes to native
mode with the stack at `STACK_TOP` and the direct page and the data bank at
zero, and A, X and Y 16-bit (`start_native()`, an inline for a hand written
entry), then runs the
`Main.emulation_reset` that is copied over `reset_game`; so that reset is
portable code, and a machine level one is refused. If it returns, the processor
stops. A vector may now enter a body written at the machine
level, which is placed too; and a body that machine code names in an operand
(`asm.jsl(long(game))`) is placed when a vector reaches it, as one that a
portable body calls is.

**The stack: built 2026-12-19.** The processor's stack is reached by two
words of the language, written like `load` and `store` with the type first:
`stack_push(UInt16, value)` and `stack_pull(UInt16)`, which as a statement drops
the top. The library class `Stack` (`from snes.stack import Stack`, in
`glorp:snes/map.yaml`) is a static `@inline` method of each, laid out where it
is called: `Stack.push_u16(x)`, `Stack.pop_u16(x)` (which is
`x = stack_pull(UInt16)`) and `Stack.drop_u16()`, for `u8`, `u16` and `u32`.
There is one for each width because a static method is not chosen by what it
is given, and a pull is given what it is pulled into because an inline is
laid out as statements, so has no value to give back; `stack_pull` itself is a
value, `x = stack_pull(UInt16) + 1`. The 65816 lowers them as `pha` and `pla`
(a byte with `m` set, a long as two words, the high one pushed first). The
frame is read from the stack pointer, so what is pushed is added to every
slot as it is (what lowering did already for its own pushes). **A block pulls
all that it pushes and only that:** the push and its pull are in one block,
and a `return` or `goto` after a push that is not pulled is refused, as what is
left would be taken for the caller's address. The processors that have one
raise `pha` and `pla` back (the 65816 at the width `m` says, the 6502 a byte)
where the push and pull pair up in a block; a function that does not is left
as the instructions. MIPS I has no stack instruction, and refuses it with
that reason. The Game Boy's `push` and `pop` of register pairs, the SPC700's
`push a`, and `phx`, `phy`, `phb` and `php` are not raised. A `Stack` of
signed types, and a pull that is a value of an inline, are not built.

**The other platforms: built 2026-12-19.** The same three things (registers
named with no map, kinds of RAM to ask for by annotation, bits as constants in a
library module) for each machine, by the machine's own manual:

| Machine | Registers (lowercase) | Kinds of RAM | Bits |
|---|---|---|---|
| NES (read) | `ppuctrl`, `oamdma`, `joy1`, `sq1_vol` | `zero_page`, `stack_page`, `cpu_ram`, `prg_ram` | `nes.bits` |
| Game Boy (read) | `lcdc`, `ie`, `interrupt_flags` (for `IF`, a word of the language), `wave_ram` | `sram`, `wram`, `high_ram` | `gbc.bits` |
| PlayStation | `i_stat`, `gp0`, `dma_gpu_chcr`, `timer1_mode`, `voice3_rate`, `spu_control` | `kernel_ram`, `user_ram`, `main_ram`, `scratchpad` | `psx.bits` |
| SNES sound | `cpu_io0`, `control`, `dsp_address`, `timer0_target` | `zero_page`, `stack_page`, `apu_ram` | `snes_apu.bits` |

The NES and the Game Boy are machines that code is read from and nothing is
built for, so their names are for reading and for the map; they have no `Main`.
The PlayStation has no made image yet, so no `Main` either: a program for it is
bodies over an executable's functions, and its variables are put in the RAM the
map says is free, in the kind they ask for. The sound processor has no vectors:
its entry is where the main processor starts it, so there is no `Main`. Its
DSP registers are reached through `dsp_address` and `dsp_data`, so
`snes_apu.bits` holds their numbers as constants and they are not variables. A
machine that is an image of another build (the sound processor's RAM in a SNES
build) has its registers in that image, and a project that is for the sound
processor alone has them in its one image. A project includes
`glorp:nes/map.yaml`, `glorp:gbc/map.yaml`, `glorp:psx/map.yaml` or
`glorp:snes_apu/map.yaml` for the bits. The values are from each machine's
documentation and were not checked against a cartridge or a disc.

Not built: a register's bits as names in the registers' own namespace (a bit is
a constant, not a field of `nmitimen`), and a cartridge's battery RAM size from
its header.

**`Main` says it, in source (the author, 2026-12-19; built the same day).** The
`vector:` patch is the low form. A program says how it is entered by one class
named `Main`, which inherits from the class its platform ships
(`SnesEntry`, from `glorp:snes/map.yaml`): each of its static methods is named
for a vector, takes nothing, gives nothing, and is the body that vector
enters. A vector it does not name enters the platform's `idle`; the one the
platform requires (`emulation_reset`) has to be named. `Main` has no fields and
no methods of an instance, and a name that is no vector is an error, so a
typo is not a helper no one enters. One `Main` to a build; its vectors are
those of the only image with a layout (`glorp.main_class`). The class is named
for the platform's entry, never the processor's: vectors are the cartridge's.
Not built: `Main` for platforms but the SNES, a `Main` that names its image
when there are several, and a real fault handler for `idle`.

**Variables declared in source: built 2026-12-19.** `name:Type` or
`name:Type = value` at a module's top level is a variable that glorp puts in
free RAM. It is read and written like a variable of the map, from portable code
and as an operand, and imported from other modules like any name. Integers,
`Bool`, `Char`, fixed point, structs, and arrays of any of them (text of a
charset included) may be declared. A function's local of the same name covers
it.

- **Free RAM** is a stretch of the map's `regions: free:` with `ram: true`.
  Code is never put there, and variables go nowhere else. Only those that built
  code names get a place.
- **Start values** are set where `start_variables()` is written, which sets
  every module's, in the order of the modules' names. A variable with a value
  that is used, with `start_variables()` written nowhere that is built, is an
  error. It is a statement of portable code; machine code calls a portable
  function that says it.

Rules made while building, for the author to review:

- `ram: true` is how free RAM is told from free space for code.
- The values are written out at each `start_variables()`, on every platform. A
  PSX executable could hold them in the image instead, which is not done.
- Nothing hooks `start_variables()` in for you: where a game starts is yours to
  choose and patch.
- A struct variable takes no value, and its fields' defaults are not applied.
- A type has to be said.

**Added the same day:**

- **`Char` and fixed point** are held as integers of their width. A start value
  is worked out to those bits when building, and code reads the bits.
- **In a machine level function**, `name:Type` on its own line is storage that
  only that function's text names. It takes no value. In portable code it is an
  error: a local there says what it starts with.
- **A patch** `{name: n, what: 'module::var', to: 3}` gives the variable's
  start value in place of the declared one. It takes `name`, `what` and `to`
  only, and is part of the build, not a change listed when applying.
- **Annotations.** A map array of type `Annotated(UInt8[256], "zero_page")` is a
  range, which nothing else of the map may be in. `x:Annotated(UInt8, "zero_page")`
  is put in a range that provides every word it asks for, and only there.
- **An unbound helper on the 65816** is placed and called by `jsl`.

**Annotations on the rest: built 2026-12-19.** `@annotate("...", ...)` goes on
a function, method, struct or class, and `Annotated(type, "...", ...)` on a
parameter, a return type, a struct field, a local, a constant (a static one
too) and a variable. Each annotation is a string literal, as `"align(4)"`, the
author's ruling: it is only read when building. They are kept in the tree and
printed back, and change nothing that is built; only a variable's are read, to
pick its range. A constant with no type written cannot be annotated.

A variable declared in source cannot be named in a patch's `when`.

**Annotations (the author, 2026-12-18).** Metadata can belong to a whole
item or to a part of one, and a decorator cannot name a part (one parameter
of a function, say). So there are two forms, one for each case:

- `Annotated(type, annotation, ...)` for a part: a parameter, a field, a
  variable. The type is the first argument and the annotations follow. The
  annotation changes nothing about the type; readers that do not know an
  annotation ignore it.
- `@annotate(annotation, ...)` for a whole unit: a function, a struct or a
  class.

Written with brackets in Python (`Annotated[int, x]`); here it is written
with parentheses, because glorp has **no generics or templates**, and
brackets are what Python uses to give a type a parameter. The author thinks
generics are not feasible ("down that way lies madness"), so there are none.
What each annotation means
(zero page, alignment and so on) is not decided. The existing decorators
(`@static`, `@pack_into`, `@reserved`) are not changed by this.

**No templates, macros or compile-time marks (the author, 2026-12-18).** There
is no way to say "this is a job for the compiler", and none is wanted. The
compiler is expected to do as much at build time as it can, and whatever it
cannot is left to run on the game console. What templates and macros exist
for is already a design constant here. "Clever redefinitions" are not done
yet and will probably come.

**Ranges and annotation words (the author, 2026-12-18).**

- The vocabulary is emergent. If an annotation can apply on every platform,
  use cross-platform words; if it belongs to one platform, use that platform's
  words. Nobody can list them in advance; they are named as they are hit.
- A range is declared in the map as an annotated array of a declared size,
  which gives the range. A variable (or whatever needs a place) then says
  by annotation what it needs there. (Built: see above.)
- **A string's charset goes on a type** (a class that owns it), not in the
  map.

**To do (not started):** look at what glorp already knows about each platform
before designing the platform map.

### Arrays, declarations, literals (the author, 2026-12-18)

**Decided.**

- **Arrays:** `Type[]` is the general form and assumes dense packing (each
  element is the size of `Type`). `Type[length]` is the same with the length
  stated; when it is omitted the length is inferred. The length is known at
  build time.
- **Declaring a variable:** `identifier:Type = value`, where `:Type` and
  `= value` are each optional. This is the same shape as a struct field. It
  is how our own variables are declared in source (see "Variables, maps and
  platforms").
- **A character not in the charset is an error:** it cannot be resolved.
- `goto` and proper conditionals: see "goto and conditionals" below.
- Repointing everything, variables included: not designed up front; it is
  being worked out as the rest is resolved.

**Decided (continued).**

- **A declaration in the middle of code is nothing special.** It is a variable
  like any other, and a function is one of the scopes a variable can have.
- **Constants are marked, not guessed.** `@constant()` (section 0) marks a
  constant. So `x:UInt8 = 5` without it is a variable with a start value, and
  there is nothing to settle about ROM against RAM here. A data table in a
  routine is a constant array with that decorator.
- **Static constants may not name a field offset.** `VOLUME_AT =
  Channel.volume` reads like the value of the field, and sugaring a pointer
  is a trap. Offsets are wanted, so the way is a dedicated class, `Offset`,
  later. Not designed. (This is about a *static constant*; the offset forms
  already built, such as `Channel.duty` in an operand, were not discussed
  today.)

- **`data(...)` goes (the author, 2026-12-18)**, since a declaration with a
  type and a value says the same.
- **A stated length must match the value.** `Type[8]` with seven elements is
  an error: there is no padding and no zero-fill (this is not C). Today's
  `data("ascii", 8, "CREDITS", 0)` already works as a check, not padding.
- **The offset forms already built** (`Channel.duty` in an operand) will be
  converted to the `Offset` class when that is reached, like the other fixes
  that come as they are reached.
- Both `goto` and repointing variables stay as said above: deferred, and
  nearly all worked out.

**To be resolved by a class.** A single character as an operand (`lda "A"`) is
an immediate number, the character's code in a charset, and not a register.
The charset belongs to a type, so a class gives the literal its meaning. Where
a declared type is in context (`credits:Text[] = "CREDITS"`) that type's
charset applies; with no type in context the class is named. Not designed.
For the class to turn a character into a number at build time, its code has
to run at build time, and a charset is a table, so it rests on arrays.

**Charsets: built 2026-12-18** (the author chose "a class with a table"; the
spellings are mine, for the author to review). A charset is a struct or class
with two `@static` members: `CHARS`, one text of its characters, and `CODES`,
a list of numbers (`CODES:UInt8[5] = [0x80, ...]`, a list is now allowed in a
static), one byte for each character in order. With no `CODES` each character's
byte is its place in `CHARS`. Written plainly (text and a list of numbers):
they are read when building, before anything is worked out. Used three ways,
all looked up when building, never at run time: `data("Text", 5, "CAB", 0)`
(a format that starts with a capital names a charset: its text becomes bytes,
numbers stay as written); `imm8(Text("B"))`, or `Text("B")` in any operand
or constant arithmetic of the machine level; and `Text("B")` in portable
code, a `UInt8`. A character the charset lacks is an error ("cannot be
resolved"), and so is text of more than one character where a number goes. A
name found in more than one module is taken from the caller's own module, or
is an error. What a charset call cannot do is in "What is left".

**Typed text: built 2026-12-19.** Where an array of a charset is declared,
quoted text is the list of its characters' bytes: `NAME:Text[] = "CREDITS"` (the
length from the text), `NAME:Text[7] = "CREDITS"` (checked: no padding, no
zero fill), rows as `Text[2][4] = ["ABCD", "EFGH"]`, a static, a struct field's
start value, a local in portable code, and an assignment to a whole local,
map array (`type: Text[3]`) or array field of a map instance. A parameter may be
`Text[2]` or `&Text[]`. After the constants pass the type is `UInt8` of the same
lengths, so there is no run time cost and a charset's array and a byte array
pass for each other.

Rules made while building, for the author to review:

- A quoted string is always the characters written, never a fill: `Text[8] =
  " "` is a length error. A fill is one character as a number, `Text[8] =
  Text(" ")`.
- A terminator is not implied and cannot be written inside the quotes unless
  the charset has it.
- A charset used this way is a class with `CHARS` and no fields. Text for any
  other array is an error ("no charset").

A text constant is like any array constant, so it reaches the image the same
way (below). `data("Text", n, "...")` still works.

**`@inline` on a method with a self (built 2026-12-19).** The call's instance
(`rig`, `voices[i]`, or a pointer) takes the place of `self` in the copy, so
`self.n` is `rig.n`; an inline method may call another on the same self. A
function marked `@inline` that has a result is refused, saying why.

**Bank of a placed array (built 2026-12-19).** A module's `@constant()` array
that code names is placed in free space; `NAME:Annotated(UInt8[4], "bank(0x82)")
= [...]` holds it to that bank. A number is the high byte of an address (the
array must lie wholly in it); a name is a bank of the map (an overlay or image)
and takes free space of that bank. A bank with no room, or no such bank, is
refused saying so. An array in a function's body is not placed (it is where it
is written), so it has no bank to ask for.

**Arrays of addresses (built 2026-12-19).** An element of a `@constant()` array
may be a part of a name the image gives an address: `VECTORS:UInt16[3]
= [low(reset), low(nmi), 0]`. It is written in the array's width when the
image is laid out, as `data` did. Nothing is worked out of it, so an element
read when building (`VECTORS[0]` in a constant) is refused, saying why; a read
when running is as any array's. Only a whole element may be an address, not
arithmetic on one.

**Charset calls, finished (built 2026-12-19).** In a portable body
`Text("AB")` is the list of the bytes of its characters wherever a value is
(`v = Text("AB")`, `v:Text[2] = Text("AB")`), and one character is its byte.
`c:Text = "B"` (or `Text("B")`) is a variable of the charset's type: one byte,
held as a `UInt8`. A class with `CHARS` and no fields is never a value class,
so it is not copied or given a space as other classes are.

**Arrays in the image: built 2026-12-19.** A `@constant()` array is bytes in the
built image, in the machine's byte order.

- **In a function's body**, `@constant()` on a line of its own and then the
  declaration put the bytes exactly where they are written, and the name is a
  label there. Code that would fall into them must jump past.
- **At a module's top level**, the array is put in free space, and only when
  something built names it. A bare name in an operand or in `data` is its
  address. An element at an index known when building is still just its number;
  at an index known only when running, portable code reads it from the image.
- An element is never assigned to or given by reference.

Rules made while building, for the author to review:

- An unmarked declaration in a body is a variable, so a table needs the
  decorator, and an upper case name like any constant.
- One list of a charset may mix text and numbers, which run together:
  `["MAIN MENU", 0]` is how a terminator is written.
- A module's array is placed in free space, never at a chosen address. One
  that must be at an address is written in a body.

### Arrays: the meaning (the author, 2026-12-18; written down before building)

**Decided (the author).**

- **An array is a type, not a place.** `Type[length]` and `Type[]` are written
  wherever a type is: a declaration, a struct field, a map variable's `type:`,
  a constant, a parameter, a result. An array can be declared and assigned
  anywhere anything else can. Anything may be an element, arrays included
  (`UInt8[3][4]` is 3 elements each a `UInt8[4]`, so the first index is below 3,
  as in C: **ruled by the author, 2026-12-18**, as the order these platforms
  most likely show).
- **Size:** an array takes length times its element's size, packed densely,
  no padding. The length is a number known when building. `Type[]` has no
  length until a value gives it one; an array with none at the end is an error.
- **Two ways to write a value.** `foo = [0, 1, 2, 3]` (every element, in
  order) and `foo = 0` (every element that value, which needs the length known
  in advance; with none it is an error). A stated length must equal the number
  of elements written; there is no padding and no zero fill, and the fill form
  is a fill the author wrote, not padding. `foo = 0` on an `foo` that is
  not an array is the ordinary assignment, so what `foo` is decides which.
- **The element type of a bare literal** comes from its first use. When that
  cannot be found the error is "the type of `foo` could not be inferred, please
  declare it".
- **Subscript:** `foo[i]`, from 0, in expressions and as a target, and in a
  machine operand (`game.physics.max_left[3]`, which is the variable's address
  plus 3 times the element's size). An index that is past the end is an error
  when building (an index error) wherever it is provable: a constant, or one
  whose range the analysis knows. One that cannot be proven is not checked and
  costs nothing at run time. There is no guard the author did not write.
- **Passing is by value, and a reference is asked for (the author,
  2026-12-18, replacing the same day's "everything passes by reference").**
  A parameter is a copy unless its type says otherwise. `&Type` as a
  parameter's type (`x:&UInt8`, `a:&UInt8[4]`) takes a **reference**: the caller's
  own variable, so a write to it reaches the caller's. The call site says so
  as well and **must**: `f(&x)`. A missing `&` where a reference is taken, or
  one where it is not, is an error. A function is compiled once, so its
  signature says which parameters are addresses; a plain parameter stays a
  value, which keeps the ABI of what the map describes. A reference exists only
  at an interface (a parameter), not in a loose variable, a field or an array:
  an alias local (`r:&UInt8 = &x`) is refused, as inline use through the
  reference does what is needed. A literal or any other value passed to a
  reference is an error (there is nothing to refer to; declare where the value
  is kept). Arrays follow the same rule: `a:UInt8[4]` is a copy and `a:&UInt8[4]` the
  array itself. `copy` is no longer needed to pass a value (the default is one),
  and is deleted (below).
- **Four things, not one (the author, 2026-12-18).** A *value* (any type), a
  *reference* (above: a place bound to a name at an interface, an address
  underneath with every use read through it), a *pointer* and an *address* (a
  bare unsigned integer of the machine's width, which `address_of` gives
  today). **A pointer is a type of its own**, `Pointer`, that stores an address
  and the type it points at; it is mostly a compiler utility, with no
  run time cost over the address. `*` **changes by the type it is on**: on a
  value it makes a pointer to it, on a pointer it gives the value (a place, so
  it may be written to). Pointer and address convert by an explicit step, the
  pointer's type being said going back. `&` is one way only: it makes a
  reference, and on something that is already a reference it passes the same
  one on (so a reference can be forwarded: `g(&r)`). **Left for when it is
  needed:** a pointer to a pointer, where `*` on a pointer variable could not
  also give its address. **Not decided:** how a pointer steps (by the
  element's size, as in C, is the likely answer). **Built 2026-12-18**, see
  "Pointers: what is built" below; `load` and `store` stay for a bare address.
- **`copy` is deleted (the author, 2026-12-18),** and its name is released:
  the default is a copy, so nothing is needed to ask for one. The compiler
  keeps a copy only where it cannot show that nobody could tell (a callee that
  never writes the parameter, nor passes it to one that does, and nothing else
  changing the original during the call; for an array in the map that is only
  where nothing that runs then writes it), so what is written is a copy and
  what is compiled is the cheaper form.
- **An array declared at the top of a module** with no `@constant()` is a
  variable ("Variables declared in source").

**What the printer writes (the implementer's call).** One layout: `UInt8[7]`,
`UInt8[]`, `UInt8[3][4]`; a list literal as `[0, 1, 2, 3]` on one line, with a
trailing comma never written and one comma and space between elements; a fill as
`foo = 0`; a subscript as `foo[i]`. Type and value are as the source gave them,
so a file round trips.

**What it lowers to (the implementer's call).** At build time an array is
a number of bytes and an element size, and a subscript with a constant index is
an address plus a number, so a machine operand needs nothing at run time. A run
time index lowers to the machine's indexed form (the 65816's `absolute_x` and
`absolute_y`, MIPS I's add then load or store). A list literal assigned to a
variable lowers to a store for each element; a fill to a loop or, for a few, to
stores; a `@constant()` array is a table in the image, read with the same
loads. A struct field of an array type takes its whole size in the layout and
`Name.field` is where its first element is.

**As built.**

- **Types and layout.** Lengths are written on a parameter, a result, a local,
  a constant, a struct field (where they may name a constant) and a map
  variable's `type:` (`UInt8[7]`, `UInt16[3][2]`, `UInt16[]`). A list is an expression,
  nested for more dimensions, and a fill is the plain value. A list of the
  wrong length or depth is an error. A list with no type takes its element
  type from its first use, or is "could not be inferred, please declare it".
- **Subscripts and fields** (`a[i]`, `g[row][column]`, `voices[i].volume`,
  `voices[1].table[j]`) are read, written and given on by `&`, in portable code
  and, where known when building, in a machine operand. **An index outside the
  array is an `ArrayIndexError`**, both a `ValueError` and an `IndexError`.
- **Portable code** loads and stores an element at the array's address plus
  the scaled index, so the compilers add only the address. A local array lives
  in the frame; a fill of more than 16 elements is a loop. A step that is not
  a power of two needs a plain index ("write it in a local first"). `Bool`,
  `Char` and fixed point arrays are held as the integers of their width. A
  struct, or an array of structs, as a whole is no value. An odd place for a
  word is the processor's to refuse.
- **Passing.** `&Type` takes a reference and the call says `&` too; an array
  given by value is copied by the caller. A row (`g[1]`) is given by value or
  by `&`. The copy is skipped only when the array is the body's own, the
  callee's body is known and never writes it, and no `&` of it is in the same
  statement; what is allowed never depends on the skip. What is passed is an
  address (two words on the 65816, one register on MIPS I).

**Array results (the author, 2026-12-18): nothing to build.** An array is not
a result; where one can be, an address is what is handed back (the natural way
on these machines), and the likelier use is a reference passed in. To be
revisited when real use shows what is wanted.

**Pointers: what is built.** Decided while building, for the author to
review: the type is written `Pointer[T]` (T an integer, Bool, Char or a
struct); an address becomes a pointer by `to_pointer(T, address)` (like
`load(T, a)`; the word `pointer` was taken by existing code) and a pointer
becomes an address by an integer conversion, `UInt32(p)`; `*x` on a value makes a
pointer to it (the local is boxed, as for `&`), on a pointer it is a place
(`*p = v`); `p + n` and `p - n` step by the size of the integer pointee;
`==` and `!=` compare pointers; a struct pointer is reached by `p.field`, and
`&*p` passes the pointee by reference. Checked: a number is no pointer, a
pointer is no number, pointees must match at assignments, returns and calls.
Written as the address type underneath (no run time cost). The pointee type is
not checked past an entry that declares only integer arguments. The limits are
in "What is left".

**Pointer is a class, and has a long form (built 2026-12-19).** `Pointer` is
the class's name for the type and for its constructor: `Pointer[UInt8]` is the
type and `Pointer(UInt8, address)` makes one of an address (the first
spelling, `to_pointer`, is still read and printed as `Pointer`). A pointer
to a pointer is `Pointer[Pointer[UInt8]]`, made of an address as
`Pointer(Pointer[UInt8], address)`; a bare `Pointer` as what is pointed at
(`Pointer(Pointer, address)`, `Pointer[Pointer]`) is a pointer that says no
more, which any typed pointer may be given where it is wanted and may be
given. `*pp` on a pointer to a pointer is the pointer it holds (a place: `*pp =
q` stores an address), and a pointer to a pointer steps by the size of an
address. `*` of a pointer variable is still its value, so a pointer variable's
own address is made as `Pointer(Pointer[T], address_of(p))` of a variable in
memory. Run on the trace on the 65816 and on MIPS I.

**Order of building** (done): the type, literal and subscript with struct
fields and operands; parameters by value and by reference; arrays in portable
code; inference and the map's `type:`.

### goto and conditionals (the author, 2026-12-18)

**Decided.**

- **`goto` is an unconditional jump, and it jumps to a label.** No other
  target, no alternative. The condition of a conditional jump sits above it,
  not in it. So `goto` is not blocked by the analysis below, and is built
  (2026-12-18); it is only useful where the jump is unconditional. The platforms'
  own words for the same thing (`jmp`, `bra`, `jp`, `jr`) are what it lowers
  to, short or long form as the distance allows.
- **Proper conditionals come next, by themselves.** They are lifted from and
  lowered to the machine's branches. They differ by machine: a comparison is
  sometimes several instructions, and a branch is often one instruction that
  reads flags an earlier instruction set. So lifting needs an analysis (which
  instruction set the flag the branch reads, and whether anything between could
  change it), a piece to be bitten off alone. (The flow engine proposed in
  `design.md` may host it; not looked at.)
- **Loop structures follow it:** inferring them and defining the basic ones.
  A loop is a branch back to an earlier label, so it needs conditionals first.

**Built since (2026-12-18): `label` and `goto` among portable statements.**
The author asked why they were refused and said to allow them. Both lower to
each compiler's own jump (`brl` on the 65816, `beq zero,zero` and a filled
slot on MIPS I); a label the body names itself is kept from the names the
lowering makes (`else_1`). **A label is at the top of the body, not inside an
`if` or `while`**, because what is surely assigned on a jump into a block is
not worked out (refused, with that said). A `goto` may be anywhere, so it can
leave a block. What is surely assigned at a label is what holds on every way
in, the fall into it and each goto to it, found by going round until a goto
back changes nothing more. Not done: a label inside a block (needs the
assigned-state to be worked out for a jump into it); the short `bra` for a
portable goto (it uses the long form).

**Conditionals: the first step (built 2026-12-18).** The author chose "a
machine-level if, all branches", with no analysis. A branch is its own node,
`ASTBranch(condition, target)`, written `if flags.zero: goto done`, and it is
one instruction: layout gives the processor's branch for the condition,
and `decoder.lift_jumps` writes one for every branch to a label of the
function, so a decoded function reads and rebuilds the same bytes. A condition
is what the instruction tests and nothing about what set it: a flag
(`flags.carry`, `flags.zero`, `flags.negative`, `flags.overflow`, written
`not flags.zero` when clear) on the 65816, 6502, SPC700 and Game Boy (`jr` on
Z or C), or two registers (`reg.t1 == reg.zero`, `!=`) on MIPS I, whose slot is
the next statement, as for `goto`. An `if` whose condition is one of these
and which holds only a `goto` and no `else` is a branch; registers are no
portable values, so `if reg.a == reg.b:` that holds more is refused. The
processors take it through `branch(condition, label)` and `branch_of(node)`
(contract.py). **Limits:** a branch out of reach is made long (below); a condition
a processor has no branch for (`flags.overflow` on the Game Boy, a flag on MIPS)
is refused when laying out; the 6502 and Game Boy readers only decode, so
their round trip is tested as text; the SPC700's `cbne`, `dbnz` and bit
branches, the 65816's `bra`, and the Game Boy's conditional `jp`, `call` and
`ret` are left as instructions. Lifting a comparison and long branches
followed the same day: see "Conditionals: compare and long" below.

**Conditionals: compare and long (built 2026-12-18).** *Compare and
branch.* `ASTCompareBranch(register, operator, operand, target)` is written
`if reg.a >= imm8(5): goto top` and is two instructions: the processor's
compare, then the branch on what it set. The relations are the four a
compare decides alone, and **unsigned**: `==`, `!=`, `<`, `>=`; `>` and `<=`
are written too and made of those, with nothing for the programmer to do (next
paragraph but one). The 65816 and 6502 compare a, x or y
(`cmp`, `cpx`, `cpy`), the SPC700 `cmp` of a, x or y with an operand, the Game
Boy `cp` of a; on the Game Boy the carry after a compare says *smaller*, so
`<` is `jr c` there (`COMPARE_BORROWS`). MIPS I has no compare of this kind
(its branch compares two registers). The decoder joins a compare to the branch
**directly after it** that reads one of those flags. That is the whole
analysis, on purpose: with nothing between them nothing could change the flag,
and a label between them (something jumping into the branch alone) keeps
them apart; a signed branch (`bmi`, `bpl`, `bvs`, `bvc`) is not joined, as
a compare alone does not decide it. The two are joined only where layout would
give both back exactly. *Long branches.* A branch that does not reach is made
as its opposite stepping over a long jump (`beq +3` then `brl`), the way a
`goto` is made long, so layout settles both together; the lifting does not
rejoin that form, so a decoded long branch stays two instructions. MIPS I
has none (`LONG_BRANCHES` is false). *`>` and `<=`.* A compare has the register on
its left only, so swapping the sides (`a > x` as `x < a`) is not possible: the
other side is an operand, a constant or a place in memory, and would have to be
loaded into a register first, clobbering one. What is done instead: with a
constant one more, `reg.a > 5` is `reg.a >= 6` and `reg.a <= 5` is `reg.a < 6`
(one branch, when the constant is under 0xFF, so one more fits whichever
width); otherwise `>` is the compare, `beq` over a `bcs` to the label, and `<=`
is the compare, then the branch on smaller and the branch on equal, each to the
label. The decoder does not rejoin these into `>` or `<=` (it lifts the single
branch it sees). **Not done:** a compare that is not
directly before its branch (with other instructions between, which means
knowing each one's flag effects and that it does not move the register or the
operand); signed relations (a signed `>` is a different compare of the overflow and
negative flags).

**Conditionals: while (built 2026-12-18).** A loop at the machine level is
`while <test>: <block>`, the test being what a branch or compare and branch
takes (`while reg.a < imm8(5):`, `while not flags.zero:`, `while reg.t1 !=
reg.zero:`), with machine statements in the block, and nesting. It is
`ASTLoop`, a kind of `ASTWhile` that holds a test where the portable while
holds an expression. **Lowered** as the shape a top-tested loop has: a label,
the test's opposite as a branch out (`bcs` for `<`), the block, a `goto` back
and the label that is out, so the branches and the jump are made long where
they have to be. **Lifted** by the decoder, after its branches and compares,
from exactly that shape: a label, then a branch or compare and branch to a
later label, then a block ending in a `goto` to the first label directly
before the label the test goes to. It is not lifted if anything else names the
loop's two labels (a `continue` or a `break` to them), or anything outside
goes to a label inside the block, as the loop would then have more than one
way in; a loop that the other shapes make (a test at the bottom, which jumps
in at the test; a `jmp` that is long though short would reach, which is not
what a goto gives back) stays as instructions. The smallest loop is found
first, so loops nest. **Limits:** the way out is a label, so a loop that ends
the function (its test going to the address past the end) is not seen; a
bottom-tested loop (`do ... while`), which is the form compilers of this
machine's code likeliest write, is the next shape, and it needs its own
statement; a loop gets no counter or for-form.

The author said (2026-12-18) that building out the whole conditional graph is
not wanted yet. Open: how decoded code gets locals, so a lifted condition for
now would name registers and addresses.

## 5. One name for what is the same on every machine

**Wanted.** One name for what is the same on every machine.

- **Decided (the author, 2026-12-19): there is no `add()`.** The operators
  are the names: `+`, `-`, the bitwise operators and shifts mean the same on
  every machine, and each is the dedicated method of its class (`add`, `sub`,
  `mult`, `div`, ... in section 7), which is built. What
  `intermediate-language.md` asked of `add(a, b)` is `a + b`.
- **What is left of this section** is the other direction: reading a
  machine's own instructions back as those operators, so that a decoded
  function can say `x + 1` and not `clc` and `adc`. The first part is below.
  Whether `asm.adc` and a sum may mix in one function is still open; while
  asm is not allowed in a portable body, a function is raised whole or not
  at all.
- **Built (2026-12-19): the machine's own operations read as sums.** The
  author asked for the add, subtract and the rest to be transparent: raised
  to something as plain as `x = x + 1`, and lowered back. At the machine
  level, where the operand is the processor's and no variable is, that is
  `reg.a = reg.a + 5` (`ASTRegisterOperation`), the same step as
  `if (reg.a >= imm8(5)): goto top` already is for a compare and a branch.
  `+` is the carry cleared and then the add (`clc`, `adc`), `-` the carry
  set and then the subtract (`sec`, `sbc`), and `&`, `|`, `^` are `and`,
  `ora`, `eor`. Layout gives the instructions (`Reader.operate`) and the
  decoder reads them back (`Reader.operated`) only where layout would give
  exactly the same instructions, so the raise is never a guess. The portable
  form of an immediate is the literal: `imm8` and `imm16` are for lowering
  to choose, from the register's width in the state (`asm.adc(imm(5))` is
  as wide as `m` says, and is refused where `m` is not known). An `adc`
  with no `clc` directly before it, or with a label between, stays an
  `asm.adc`, as it takes in whatever carry arrived. A branch on the carry
  after it still reads what the operation set. Built for the 65816 and the
  6502, which share the accumulator's operations, and then for the rest
  (2026-12-19). The 6502 and the Game Boy are read and not written, so they
  raise only; the SPC700 and MIPS I raise and lower. The operations are `+`,
  `-`, `&`, `|`, `^`, and a shift left or right by a number: by one on the
  accumulator machines, which have no more (`asl a`, `lsr a`, `sla a`,
  `srl a`), and by 0 to 31 on MIPS. The statement is `reg.a = reg.a + 5`
  where the instruction works on the register it sets, and where it does not
  (MIPS) it has the other one: `reg.t0 = reg.t1 + reg.t2`, `reg.t0 = reg.t1 +
  5`. A subtract of a number on MIPS is the add of its negative (`addiu`), a
  number has to fit the instruction's immediate (16 bits signed for an add,
  16 for the logic, 5 for a shift) or is refused, and a write to `zero`
  (the nop) and a shift that fills with the sign (`sra`) are not raised.
  The Game Boy needs no carry set, and the SPC700 clears it (`clrc`) for an
  add and sets it (`setc`) for a subtract, as the 6502 family does. There is
  no multiply or divide on any of these to raise (they are calls).
- **Built (2026-12-19): a function of sums and copies of variables is raised
  whole, and not byte for byte (the author).** `glorp decode --portable` (and
  `decoder.raise_function`) writes `lda x`, `clc`, `adc #1`, `sta x` as
  `x = x + 1`, for the fragments in `isa/w65816/raising.py`: a sum or a
  logic of two things stored in a third, a few `inc a` or `dec a` between a
  load and a store, `inc` or `dec` of memory, and a copy of a variable or a
  number, with a shift of one as well. Each variable has to be as wide as A
  is where `sep` and `rep` of the function put it, and `rts` or `rtl` has to
  be the last statement. It is all of a function or none, as assembly is not
  mixed into a portable body. The fragments are said once in tokens
  (`glorp/raising.py`) and each processor says what its instructions are
  (`isa/*/raising.py`): the 65816, the 6502 (bytes), the Game Boy (`ld a, [P]`
  and `ld [R], a` of a whole address) and the SPC700 (`mov a, P` and `mov R,
  a`, of a whole address: the decoder does not name direct page operands, as
  what they reach depends on the direct page flag). MIPS I follows what its
  registers hold instead (below).
  What lowers back is the compiler's smallest form, which is not the hand's
  bytes, so this is a rewrite of the function and not a read of it.
- **Built (2026-12-19): the smallest form, and then the fastest.** Where
  equal in meaning, the compiler picks the form with the fewest bytes and,
  of those, the fewest cycles (`isa/w65816/forms.py` counts both from the
  manual's tables). `x = x + y` on a byte or a word of memory, with `y` a
  number or a variable as wide, is the load, the operation and the store in
  the width of `x`: no copy to the frame, and for a byte no widening and
  masking. A step of a few is `inc` or `dec` of A, or of memory where a 16
  bit address reaches it, whichever is smaller (`x - 3` on a word is three
  `dec a`, and `x - 1000` the subtract). A 32 bit value and an expression of
  more is still the general form.
- **Built (2026-12-19): loops, branches and fields.** `glorp decode
  --portable` now raises a function that branches, where all of it is
  fragments and structures (`raising.py`). A load of a variable, a compare
  with a number or a variable and the branch on it, with its labels, is:
  - `if (x < 5):` where the branch skips a block, and its `else:` where the
    block ends in a jump over another;
  - `while (x < 5):` where a label at the top, the test, the block and a
    jump back to the label make the loop;
  - `do while (x < 5):` where the test is at the bottom and jumps back;
  - a branch on zero after a load (`beq`, `bne`) is `x == 0` or `x != 0`.
  Each label has to be gone to the way its structure says, so the jumps
  nest; a structure that ends where another does (an `if` holding a loop
  that exits where it ends) shares the label. A block may not change the
  width the processor has noted (a `sep` or `rep` inside it), as it is done
  or not done. Anything else, a jump out of the middle, a signed branch, a
  branch not directly after a load, keeps the function as instructions. It
  works on the 65816 (raised and lowered, run on the trace against the
  original bytes), and is read-only on the 6502, Game Boy and SPC700, whose
  tests read the text.
  The fields of a map variable that is an instance of a struct are named
  where the decoder reads them (`Project.field_variables`): `player.hp`, and
  `player.pos.x` for a struct in it, each one number; an array field is not
  one. A function of them is raised as `player.hp = player.hp + 5`.
  **MIPS I (built, straight-line only)** follows what its registers hold
  (`isa/mips_i/raising.py`): a `lui` and an `ori` or `addiu` make a number,
  and a load or store off a register that holds one is the variable at that
  address (any mirror of it), so `lui`, `ori`, `lw`, `addiu`, `sw` is `x = x +
  1`. A register holds a number, a variable, or one operation of those, until
  it is stored; a narrow variable is only worked where the result is the same
  at its width (not a right shift). The loads that extend the sign are left
  out (a variable has no sign there to say which), a load's result may not be
  read by the next instruction (the delay slot gives the old value), and the
  function has to end in `jr ra` and a nop. Run on the trace against the
  original. A branch or label on MIPS is not raised yet, so no `if` or
  `while` there.
  **Methods are not built**: a method takes its instance as `self` by
  reference, which a function the game wrote for one fixed instance does not,
  so raising it as a method would be another function. What it needs is the
  map to say the function is a method, and which `self` the calls pass.

**Long formulas and compound conditions (raised, built 2026-12-19).** A load,
any number of steps and a store is one assignment, worked from the left as the
accumulator was: `lda a`, `clc`, `adc b`, `sec`, `sbc c`, `and #m`, `asl` is
`x = a + b - c & m << 1`, with the parentheses the printer needs where the
precedence differs from the order (`(x | 0xf) & 0x3f0`). A step is a sum or
difference with its carry made ready, an operation of a variable or a number,
a shift of one, or a run of `inc` or `dec`. A condition is a run of tests, each
a load of a variable and a jump on it, or a compare and jump on what the last
test left in A (a range is `cmp #3`, `bcc`, `cmp #9`, `bcs`): a test that jumps
over the block is an `and` with what follows, and one that jumps to the start
of the block is an `or`, and the nesting is read from where each jumps, so
`(a >= 3) and ((a < 6) or (a >= 10))` raises. An `if` and a `while` read them,
with the `else`. Two jumps to one label from a block that is then in another is
read as an `and` of the two, not as a nested `if`: they are the same program.
Tried on the trace against the instructions, on the 65816, and as text on the
6502. **Not raised:**
- **A formula that needs a place to keep a part.** A group, which an
  accumulator can only hold by storing it (to a variable, which then is a
  statement of its own, as it is) or on the stack. Raising stored parts as
  statements works now; the stack form (`pha` of the group, then an operand
  that is the stack) is not read, nor is a formula that stores part way and
  goes on with what A holds.
- **A condition across widths** (a byte test then a word test): the `sep` or
  `rep` between the tests is not skipped, so each is a nested `if`.
- **A `do while` of more than one test.**

**Multiply, divide and modulo loops (raised, built 2026-12-19, 65816).** The
processor has neither, so a hand writes the textbook loops over named
variables, and `isa/w65816/loops.py` reads two of them whole, a turn for each
bit with the count in X. The shift-and-add (`lda n`, `lsr a`, `sta n`, `bcc`
over `lda r`, `adc m`, `sta r`, then `lda m`, `asl a`, `sta m`, `dex`, `bne`)
is `r = m * n` where `r` was made 0 just before, else `r = r + m * n`; the
loop shifts both operands away, so `m = 0` and `n = 0` are written after it,
which is what the instructions did and keeps the raised function equal on the
trace. The shift-and-take-away (`d` shifted left, the bit rotated into `q`,
`bcs take` for a bit out of the top, `cmp v` and `bcc next`, `take:` `q - v`,
`d | 1`) with `q` made 0 first is `q = d % v` then `d = d / v`; a divisor of 0
gives all ones and the dividend, as lowering's loop does, so it is the same
for every divisor. Only the exact forms are read: the turns have to be the
bits of the variables, the variables all different, each label gone to once.
Division needs the variables to be unsigned, which the map says (`format:
uint`, passed to `raise_function` as `unsigned`); a variable that may have a
sign, or a field (whose format is not looked up), is left as the
instructions, as a signed `/` rounds another way. A product is the same low
bits of signed numbers, so it does not need that. Not read: the loop with
fewer turns than bits (a byte multiplier in a word), shifts done in memory
(`lsr` of an address, which the decoder does not name), the loop lowering
writes itself (its slots are the frame's, and the function around it is not
raised yet), a loop with the multiplier kept in A, and a division with no
`bcs` for the bit out. The 6502, Game Boy and SPC700 have the same loops and
are not read yet.

**Arrays (built 2026-12-19, constant indexes).** Lowering: an element of a
map's array at an index known when building is the array's name and the bytes
past it, on the 65816 as on MIPS I. The 65816 used to work the address out as
the body ran (the bank pushed, X loaded, an indexed load: about 20 bytes); it
is now `lda long(table + 2)`, the same four bytes as a variable
(`isa/w65816/expressions.py`, `_place`). Raising: where the bytes after an
array's name are a whole element inside it of the width the accumulator is,
the operand is `table[2]`, so `lda long(table+2)`, `sta` is `x = table[2]`
and `table[1] = x`, on the 65816, the 6502, the Game Boy and the SPC700
(`raising.variable_of`). The map says where the elements are, so the decoder
may name an address that is inside an array (`Project.array_elements`, a
`Decoder` argument); nothing is guessed from nearness. A map array of one
dimension of numbers, `Bool`, `Char` or fixed point is read.
**To do, for arrays:**
- **A variable index.** `lda table,x` with X loaded from a variable is
  `table[i]`. On the 65816 and the 6502 that is `ldx i` (or `lda i`, `tax`),
  then the indexed load or store, so the vocabulary has to follow what X
  holds, as the MIPS raiser follows registers; a byte element is the index, a
  wider one is the index scaled (`asl`) before it is moved to X. The decoder
  does not name direct page operands, so a direct page index variable is not
  read until it does.
- **MIPS I.** `addu base, base, index` and then a load: the register holds a
  number (the array's start) and a variable, which is an array and an index.
  `Held` in `isa/mips_i/raising.py` needs that third kind.
- **More than one dimension, and an array field of an instance**
  (`player.table[i]`), and a local array (in the frame, not the map's).

**To do: `if`, `while` and `do while` on MIPS I.** The structure of
`raising.py` (labels gone to as the structure says, nested, ending where
another does) is not processor specific, but its condition is: it reads a
load and a compare and branch on the accumulator. MIPS has no flags and no
compare: it branches on two registers being equal, and writes every other
comparison with a `slt` family instruction into a register, then branches on
that against `zero`. How:
- Give `isa/mips_i/raising.py` the labels, jumps and branches, and keep the
  register values it already follows (numbers, variables, one operation) at
  each label. Where two jumps reach a label, the values that differ are
  dropped (not known), as `flow.py` joins state for the decoder.
- Read a condition as a branch: `beq a, b` and `bne a, b` of two held values
  is `a == b` or `a != b`; a `slt`, `sltu`, `slti` or `sltiu` into a register
  and then a `bne`/`beq` of it against `zero` is `a < b` (unsigned for the
  `u` forms) and its reverse, so the `>=`, `>` and `<=` forms are a `slt`
  with the operands swapped and the branch reversed. Signed `slt` has no
  portable form yet (signed relations are a language gap), so only `sltu` and
  `sltiu` are read at first.
- Treat the branch's delay slot: it is done either way, so it is read before
  the branch, and a delay slot that is not a nop or that the target reads is
  refused.
- Share the shape code (`_if`, `_while`, `_do_while`, `_only_inside`) with
  the accumulator raiser, by asking the processor for the condition and the
  state to compare, so that it is written once.
- Test as the 65816's are: the bytes run on the trace against the raised
  text lowered again.

## 6. Optimization

**Wanted.** Everything here is opt-in. snesai's builds are compared byte for
byte with shipped blobs (`tools/glorp_check.py`), so each pass has a switch,
and off is the default.

1. **Dead code elimination.** First, because it is safe: glorp's analysis
   already knows what is reachable. Includes unreferenced functions, data and
   unreachable branches. A function named in the map is a root, never
   removed.
2. **Compile time calculation.** Constant folding (constants are already
   worked out in operands and data), then evaluating code that builds a
   table. A `*` for constants is missing.
3. **Optimization per platform.** After the first two. Peephole passes
   written by each machine's package, from rules such as a store of zero, a
   needless `sep`/`rep`, or a load that follows a store of the same place.
   A pass may not move a labelled instruction, change a timing the map marks,
   or touch machine level code that a person wrote (their instructions are
   theirs; see "Actions" in `design.md`).

What each compiler writes today, and the passes that would take the waste
out, are in `optimization-ideas.md` (none built).

**Open:** whether a pass runs on the portable tree, the machine tree, or
both; how a test proves a pass changes the cost and not the meaning (the
traces in `tests/glorp` are the way, since there is no emulator).

## 7. Everything is a class (the author, 2026-12-19)

Little of this is built yet: `class` is the one kind of type with fields, and
classes are held by value. Other types are still names the compiler knows, and
there is no overloading.

**Built (2026-12-19): the registry.** `glorp.primitives` holds the primitive
classes as classes: `UInt` and `Int` as parents with no size, `UInt8` to
`Int32` as their children with one, and `Bool`, `Char`, `Str`, `Pointer`,
`Array`, `Function` and `Float`. A class has a bases list, a size and the
methods the compiler supplies, and `order` and `method_of` find a method in the
child and then the parent. `portable.integers` reads a width and a sign from it,
so the spelling of a name is no longer how a width is known. The binary and
unary operators are tied to their method names there (`OPERATOR_METHODS`,
`UNARY_METHODS`). **The checker calls them (2026-12-19):** each operator on a
primitive class is resolved to the method of its left operand's class
(`primitives.resolve_operator`), the answer is kept as `Checked.methods`, as
`UInt.add`, and an operator the class has no method for is refused by name.
That refuses what went through as integers before: `+` or `-` on a `Bool`, `<`
on a `Bool`, `&` on a `Char`. A class that is not a primitive is not decided
here yet, so a class with its own methods is untouched and is what overloading
is built on next. Lowering does not read `Checked.methods`, and does not need to: the backends'
operator matching is how the primitive methods are built.

**Operators on a class are built (2026-12-19), in the class expansion**
(`classes.py`, before checking, where method calls are already made calls). An
operator whose left operand is a name or an array element of the map that is an
instance of a class becomes a call of the method in the table: `a + b` is
`a.add(b)`, `-a` is `a.neg()`, found in the class's order as any method is. The
comparisons are asked of the left operand's class through `is_eq` and `less`:
`==` and `<` are those, `!=` and `>=` their answers negated, `>` is neither
`less` nor equal and `<=` is either, so a class writes two methods and `a > 3`
works with a number on the right. (This replaces the swapped form, which needed
an instance on the right.) A method that compares has to give back a `Bool`,
and the call is tested against 0, as a condition. A class with no such method
is a build error that names it. The right operand of `>` and `<=` is written
twice, so it should have no effect of its own. Not built: a field as the
operand (`one.x + 1` is not looked at); an operand that is an expression; and
the method taking a class by value.

**Overloads of a method are built (2026-12-19).** A class may hold several
methods of one name that take different parameter types after `self`; a second
of the same types is an error. A child's method that takes the parent's types
overrides it, and one that takes others adds an overload; an override must give
back the same type. Which one runs is told from the arguments' types, known
here when the argument is a written number, a conversion (`UInt16(x)`), a
parameter or a local with its type written, a class instance, or an operation
of those. **A written number is the portable type that holds it** (3 is
`UInt8`, 300 is `UInt16`, -3 is `Int8`): an overload that takes that type wins,
and failing that, one integer type it fits is taken only if it is the only one.
Where more than one fits equally, or the type of an argument is not known (a
map variable, a call), the build says which and asks for a conversion; no
overload fitting is an error; nothing converts by itself. One method of a name
is chosen as before, whatever the arguments, and the checker then judges them.
Built for methods and so for operators.

**Plain functions are overloaded the same way (2026-12-19)** (`glorp/overloads.py`,
run after names are written in full and before the class expansion, which uses
the same choice for methods). A module may hold several functions of one name
that take different parameter types or a different number of arguments; two
alike are an error. Each is made a function of its own, named by its name and
its parameter types (`f_UInt8`), and each call is written with the name of the
one it runs, chosen as for a method: by type, a written number being the
narrowest type that holds it. A call inside a method of a class is chosen too.
**A map entry or a patch that names an overloaded function or body by its name
alone is refused**, as the name does not say which; naming one by its types in
YAML is not built (so an overloaded function cannot be bound or replaced, only
called). The result's type never picks. Static functions of a class are still
one to a name.

**Built (2026-12-19): the floating and fixed point classes.** `Float32` and
`Float64` are children of `Float` (4 and 8 bytes), and `Float` holds the
arithmetic and the comparisons (`add`, `sub`, `mult`, `div`, `neg`, `less`,
`is_eq`) and no bit operation or `%`. Fixed point classes are made as they are
asked for, one for each width and fraction (`UFixed16F8`, `Fixed8F3`), as the
names are too many to list: `UFixed` and `Fixed` are the parents, children of
`UInt` and `Int`, so a fixed point class finds the methods of the integer it
is held in, and a class has its size and its `fraction` bits. This settles
the open question below as "a class built on the integers", which the author
should confirm. The registry knows them; the type check in the tree still
refuses `Float32` and `Float64` as a type of a variable, as there is no float
code to build.

**Not in the registry (from the first paragraph of this section):** `pow`, as
`**` is not an operator yet. **Proposed, and built that way:** the
four comparisons with no method in the table (`!=`, `>`, `<=`, `>=`) are made
of `is_eq` and `less`, by swapping the operands, negating the answer, or both,
so a class writes two methods and not six.

### The model

**Decided.**

- The compiler's internal model is class based. Everything is a class: a type
  has to be a class to exist. That includes the integers and functions.
- A method is a function that takes its instance first. A function over a
  struct is the usual form of that and not the only one: a `UInt8`'s instance is
  its raw value, not a struct holding one.
- Only what is used is compiled: values, functions and methods. A class with a
  hundred methods of which eight are used puts eight in the build.
- **`Function` is a primitive**, with its own rules. There is no `Callable`
  above it: that would be an abstract class, and abstracts are not supported
  yet.

**Proposed**, the rules of `Function`:

- It can be called, and what that means is the compiler's: a call cannot be
  written as a method call, which would be a call again, without end.
- It is known at build time, so a call names its target. A function chosen at
  run time stays out, as virtual calls do.
- It carries no data, so a method of an instance that is known only at run
  time cannot be held as a value.
- It cannot be inherited from. A class of one's own may be callable, with
  `__call__`, which is an ordinary function.
- It costs nothing unless used.

### Overloading

**Decided.** Operators are overloaded as C++ does it, not found at run time as
Python does: the dunder methods are overloaded, and the compiler picks by the
types when building. Any function may be overloaded, not only a dunder. Unlike
C++:

- Nothing converts by itself, so candidates are not ranked: one fits, or it is
  an error.
- A child class's method does not hide the parent's others of that name.
- Nothing is searched for by the arguments' types beyond what is in scope and,
  for an operator, the two operands' classes.

**Proposed:**

- A written number takes the other operand's type where an overload allows
  it, and otherwise exactly one overload has to fit. `speed * 2` on a fixed
  point number is times 2.0.
- There is no `__radd__`. A dunder taking both operands may stand in either
  operand's class, as in C#.
- The result's type never picks the overload.
- A patch names a body by its name, so an overloaded one needs the types
  said, or is refused.
- A child class's method with the parent's parameter types overrides it;
  other types add an overload.

### Operator names

**Decided (the author, 2026-12-19).** Short standard names, not Python's
dunders. All but `**`, `give` and `assign` are built (2026-12-19).

| Written | Method | Written | Method |
|---|---|---|---|
| `a + b` | `add(self, other)` | `a & b` | `bit_and(self, other)` |
| `a - b` | `sub(self, other)` | `a \| b` | `bit_or(self, other)` |
| `a * b` | `mult(self, other)` | `a ^ b` | `bit_xor(self, other)` |
| `a / b` | `div(self, other)` | `~a` | `invert(self)` |
| `a % b` | `mod(self, other)` | `a << b` | `bit_lshift(self, other)` |
| `a ** b` | `pow(self, other)` | `a >> b` | `bit_rshift(self, other)` |
| `-a` | `neg(self)` | `a < b` | `less(self, other)` |
| `a == b` | `is_eq(self, other)` | `x = a`, a's side | `give(self)` |
| `x = b`, x's side | `assign(self, other)` | | |

`a ** b` is a raised to the b-th power; `**` is not an operator yet. `*` and
`/` are (2026-12-19): the calls `multiply` and `divide` are gone, a quotient
rounds toward zero, and `mult` and `div` are the methods a class writes for
them.

**Open:**

- `and`, `or` and `not` would take each side as a `Bool` and work on that;
  how a value becomes a `Bool` is not settled.
- Casting as a whole is not solved (the author, 2026-12-19). What is needed
  is a truthiness index: what each type's values are as a `Bool`.

### Order of operations and conditions

**Decided (the author, 2026-12-19).** Precedence is Python's, and parentheses
are needed only to change it. A condition of `if`, `elif` or `while` is in
parentheses, as each term of an `and` or an `or` is, and what a `not` is on
unless it is a name or a call; one name or call alone may go bare. The parser
refuses the rest, and the printer writes them so. (Built.)

### Generics

**Decided.** Generics are internal: glorp's own types, `Array` among them, may
take parameters, and a user's declarations may not. A kind of collection is
added when one is met in real use. Run-time dynamic behaviour, as Python's
lists and dicts have, costs too much for these machines.

### Types and operators (the author, 2026-12-19)

**Decided.**

- `struct` is folded into `class`. Fields are written as before, with the
  static and constant notations. (Built.)
- Classes are held by value. (Built.)
- The existing types become classes.
- Operations become methods with reserved names, called by their operators
  by preference. The names are under "Operator names" below.
- The primitives, none of which is of one platform; an annotation, or
  optimization when compiling, chooses what each platform does:

| Primitive | Is |
|---|---|
| `Int` | a signed integer |
| `UInt` | an unsigned integer |
| `Bool` | true or false |
| `Pointer` | a pointer, a generic |
| `Array` | an array, a generic |
| `Function` | a function |
| `Float` | a floating point number of any precision |
| `Char` | one character, of any kind |
| `Str` | an array of chars, with functions of both arrays and strings |

**A width belongs to a child class (the author, 2026-12-19).** `UInt8`,
`UInt16` and `UInt32` are direct children of `UInt`, and `Int8`, `Int16` and
`Int32` of `Int`. The common code is the parent's, and the child carries the
size for the compiler to read. An annotation such as `bits(8)` stays possible,
should it ever be needed, but is not how a width is normally said.

**Proposed:** the size is said as a class already says it, `@size(1)` on
`class UInt8(UInt)`.

**An instance is one packed block (the author, 2026-12-19),** its fields in
declared order, wherever it is. A compiler may reach a field however is
cheapest, but may not move fields apart or reorder them, so that structured
data can be both built and read.

**The long names are built**: `U8` to `S32` are now `UInt8` to `Int32`, and a
short name is refused with the long one. They are still names the compiler
knows, not yet classes.

**Fixed point and floating point names (the author, 2026-12-19).** Fixed point
is `UFixed16F8` and `Fixed16F8`: the parent's name, the width, `F` and the
bits of fraction. The floating point widths are `Float32` and `Float64`.

**The fixed point names are built**: `U16F8` and `S16F8` are refused with
`UFixed16F8` and `Fixed16F8`. `Float32` and `Float64` are in the registry
and not yet types of a variable.

**Open:**

- What `Int` itself holds, and whether it wraps.
- Whether `=` is assignment that a class may define, or `==`.
- What `Float` is on a machine with no floating point.
- Where fixed point is: a class built on these, or a form of `Float`.

### What has to change for it

**Proposed**, in this order:

1. The primitives as classes, whose methods the compiler supplies, in place
   of type names it has special cases for (`held_values.py` among them).
   The registry is built, and the integer helpers read it. Still special
   cased by spelling: `INTEGER_TYPES` in the tree, `fixed_parts`, and the
   checks in `held_values.py`, `constants.py` and the checker.
2. Operators as methods, with overloading. Built for the operators (`*` and
   `/` included). Still to come: `load`, `store` and the conversions as
   methods or overloads.

The search for what is used follows ordinary calls only, not the operands of
assembly or `address_of`. Not tried: what a function reached only that way
does.

### Also open

- How `self` is passed: by value, which needs no address, or by reference,
  as section 4 has it now, which a method that writes it needs.

