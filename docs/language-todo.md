# The language: what is wanted next

Written 2026-12-17 from the author's list, and kept up to date as it was
built (2026-12-18): the running list below says what each item came to, and
the sections say how. Where the author has ruled, it says **Decided**; the
rest is **Proposed** or **Open**, in the words the other pages use (see
`docs/intermediate-language.md`, "The portable level, first version").

The order below is the suggested order of work, not the order the author gave
(which is the numbers). 1 before 2, because 2 reads what 1 keeps; 3 before 4,
because a class is a struct.

## The running list (the author, 2026-12-18)

What is still wanted of the language, after structs and `@static` constants.
Each has no section of its own yet unless it says so. The author's ranking:
**`label` is the lowest hanging fruit; literals are the highest value.**

| Item | Notes | Ranking |
|---|---|---|
| classes | **Built 2026-12-18** (section 4): their own keyword, methods with a written `self`, multiple inheritance in Python's order; a method is a function of its own for each (type, definer, method), placed in free space where no patch binds it; works in portable code and across modules; structs are taken by `&` reference. Left: see "Not built" in section 4 | |
| pointers | **Built 2026-12-18** (see "Pointers: what is built" under "Arrays: the meaning"): `Pointer[T]`, `*` on a value and on a pointer, `to_pointer(T, address)`, stepping by the pointee's size. Left: pointers in struct fields and the map, pointer to pointer, `p[i]`, `p - q` | |
| arrays | **Built 2026-12-18 (see "Arrays: the meaning" and the lowering notes under it)**: in a struct, in the map, as locals, passed by value and by `&`, rows, elements, struct fields. Left: array results, arrays that are not integers, a struct from another module as a field | |
| `label` | **Built 2026-12-18**: a keyword; `label wait`, no quotes, an identifier in its function, hiding another name is a warning (see intermediate-language.md); also allowed among portable statements, 2026-12-18, at the top of a body only | lowest hanging fruit |
| `goto` | **Built 2026-12-18**: an unconditional jump to a label, and nothing else; lowered to each processor's short or long jump, lifted by the decoder (see "goto and conditionals" below and intermediate-language.md); also allowed among portable statements, 2026-12-18 | |
| proper conditionals | **Built 2026-12-18**: a branch is `if <condition>: goto label`, and a compare and branch is `if reg.a >= imm8(5): goto label`; both lowered to and lifted from each processor's own instructions; a branch out of reach is made long (see "Conditionals: the first step" and "Conditionals: compare and long" below). `while` loops built too (see "Conditionals: while" below). Left: other loop shapes, and a compare that is not directly before its branch | |
| literals | **Built 2026-12-18** (a charset class; see "Charsets" under "Arrays, declarations, literals"). Typed text (`NAME:Text[] = "CREDITS"`) **built 2026-12-19** (see "Typed text" under "Charsets"). Constant arrays, text or not, are **put in the image since 2026-12-19** (see "Arrays in the image"). Left: a charset call on a whole text outside data | highest value |

Every item above is built, each with its meaning written down in the section
it points to, and with its limits stated there. What remains is in the
"Left" and "Not built" of each, and the open questions below.

**For the author to review:** the spellings and rulings I made while
building, which were marked "not decided" or not discussed: `Pointer[T]`,
`to_pointer(T, a)` (not `pointer`, a name in use) and stepping by element
size; the charset class (`CHARS` and `CODES` statics, a capitalised data
format naming it, `Text("A")` as the lookup); the branch condition spellings
(`flags.zero`, `not flags.carry`, `reg.a == reg.b`, `reg.a >= imm8(5)`),
unsigned compares only, `>` and `<=` made by a constant one more or two
branches; and the machine-level `while` as a top-tested loop. Each is in its
section, and each is cheap to change now.

## 0. Types start with a capital

**Decided (the author, 2026-12-18). Built 2026-12-18, except `@constant()`
and the longer names (below).** Every type
name starts with a capital, including the ones that are hints to the
compiler, so that a type used raw reads as a type (a typed initializer) and
not as a magic function. A breaking change, taken at once: the lowercase
spelling stops being a type and says what it is now.

**Proposed spellings** (the author to rule on each):

| Now | Proposed |
|---|---|
| `u8` `s8` `u16` `s16` `u32` `s32` | `U8` `S8` `U16` `S16` `U32` `S32` |
| `u16f8` (fixed point) | `U16F8` |
| `bool` `str` `char` | `Bool` `Str` `Char` |
| `f32` `f64` | `F32` `F64` |
| struct names, `pad(n)` (see 3) | `Channel`, `Pad(n)` |

**Decided (the author, 2026-12-18).**

- Types and constants colliding in spelling (`U8` against `TICK`) is a known
  flaw of the scheme with no elegant fix. Let them collide for now. Longer
  type names (`Uint8`, `Int16`) are wanted eventually: a deferred todo, to be
  done when the types are settled.
- Syntax is only convention; hard checks are opt-in. So a `@constant()`
  decorator is added (like `@inline`): the compiler then checks the
  constant behaviour at compile time (all upper case, a value known at
  compile time, never assigned). Without it nothing is checked.
- A call with a type in its name makes two ways to do one task, so it goes.
  The type becomes an argument, passed raw: `load(U16, address)`,
  `store(U16, address, value)`, `load(U32, address)`.
- Data format hints (`"uint"`, `"ascii"`, YAML `format:`) stay as they are
  for now. When the types are settled they are brought up to match: deferred.

**Built:** items 1 to 3 and 5 below, and item 4 for `load` and `store`
(`Pad` was already capitalised). The lower case spellings fail in the parser
and the checker with "now written ...". `load` and `store` keep their type on
the call (`ASTFunctionCall.type`), apart from the arguments, so the compilers
read the same arguments as before, and the printer writes it back first. The
type name is checked as an integer type there. `F32`/`F64` are not types in
the code (nothing used them).

**`@constant()` built (2026-12-18).** The author's ruling: an upper case name
is only a convention, and `@constant()` is the explicit marker that opts in to
compile time checking that the thing really is a constant. It goes alone on the
line above a top level assignment, `@constant()` then `TICK:U8 = 4`, and is
kept on the node (`ASTConstant.marked`) and printed back. It is not part of
`meaning()`. A marked constant is refused if its name is not all upper case, or
(as every constant is when building) if its value cannot be worked out, or it
is assigned to. **Not done:** "without it nothing is checked". Today an
unmarked top level assignment is still a constant, and still has to be upper
case, because there is nothing else it could be until variables are declared in
source ("Arrays, declarations, literals"). **They are since 2026-12-19** (see
"Variables declared in source"), so an unmarked top level declaration is a
variable and only a marked one is a constant. A static in a class is still a
constant with no mark.

**The todo.** A smaller job than it looks, as the language is young: no
`.glorp` file in the repo names a type yet.

1. `ast.py`: `INTEGER_TYPES`, `BOOL_TYPE`, `TEXT_TYPES`, `CONSTANT_TYPES`,
   `FIXED_TYPE` (the pattern, and `fixed_parts`), `_check_type`, and the
   error texts that list them.
2. A lowercase type is an error that says what it was meant to be
   (`u8 is no type, did you mean U8`), in the parser, so that old text fails
   loudly and tells the author the fix.
3. `portable/` (checker, integers, scope), `lowering.py` and both
   compilers, `constants.py`, `modules.py` (the language's own words that a
   module may not take), `printer.py` (it prints type names), `parser.py`.
4. `load_u16`, `store_u16`, `load_u32` become `load(U16, ...)`,
   `store(U16, ...)`, `load(U32, ...)`; the old names are refused with the
   new spelling in the message. Add `@constant()` (its checks above).
5. Tests: the type names in text inside tests, about 60 across
   `constants_test.py`, `random_program.py`, the lowering tests and the
   parser and printer tests; the snesai example tests if they print types.
6. Docs: `intermediate-language.md` (the types table, the fixed point
   spelling, the constants rules), `command.md`, this page and the handoff.
7. Structs (3) and classes (4) are written with capitals from the start.

## 1. Doc comments

**Built for `.glorp` files (2026-12-18), on a module and on a function.**
Structs and classes take them when they exist. YAML (map entries) and the
generator are deferred by the author. What is built:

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

**Wanted.** Structs whose data fields go in the order of the definition.

- A field's offset is the sum of the sizes of the fields before it. There is
  no padding that the author did not write.
- **Proposed:** a struct gives `sizeof` and an offset constant for each
  field, usable wherever a constant is (`direct(P1 + Player.speed)`), so the
  hand-written offsets (`ram_c17e2c`, `pd_straight`) go. A struct describes
  RAM, ROM tables, or both: the map says where one is placed.
- **Open:** field types (the portable integers, with their byte order taken
  from the machine, or stated); arrays of structs; bit fields; whether a
  struct is checked against the map's lengths.

### Built (2026-12-18)

The language reads, prints and lays out structs as written below, with the
types capitalised (`U8`, section 0, built).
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

**Built (instance form):** a map variable may say `type: driver::Channel`; its
length must be the struct's size, and `game.my_channel.duty` in a machine
operand is the variable's address with the field's offset added (an
addend). Portable code cannot read a field yet (refused, with the reason).
The map's `type` is checked only when a build reads source.

**Not built yet:** a constant worked out of a struct's
constant (`NEXT = Channel.duty + 1` is refused, and says why: the structs'
layouts wait on the constants, so the order has to be worked out); a struct
and its parent in different modules; fields of another struct's type, arrays
and bit fields; a default of text; declared statics (below).

### Instance and static members (the author, 2026-12-18)

**Ruled:** `@static` decorates anything that belongs to the type itself, and
nothing else is how it is done. Exactly one way. A member with no `@static`
belongs to each instance.

| Member | Written | Reached as | Is |
|---|---|---|---|
| Field | `duty:U8 = 0` | `my_channel.duty`, an address, or `Channel.duty`, the offset | storage in each instance |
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
Naming it needs **arrays** (`vertical_force:u8[7]`), so a table's start has a
name and `engine_physics.max_left + 1` or `absolute_y(...)` reads an element.
Until arrays are built, those stay numbers.

### Iterated form (the author, 2026-12-18)

```
struct Channel:
    """One sound channel."""
    duty:U8 = 0
    """Pulse width."""
    spare:Pad(1)

struct NoiseChannel(Channel):
    @pack_into(spare)
    mode:U8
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
- This replaces the `mode:U8 in spare` form that was proposed before.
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

- `docs/intermediate-language.md` says the lexer forbids `class`; that line
  changes when this is built.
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
- **An override cannot change the convention, the parameters or their types.**
  Only the code differs.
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

Routes (design): 1 is `@inline` (not on methods yet); 2 and 3 are the made
functions above; 4 is a build error, now only where a function **bound to an
address** takes a class and calls a method on it ("the type of v is not
known here"), as it is one function for every type.

Not built, and each says so when met:

- a struct or class **by value** (parameter, local or result): write `&`;
- a child struct given where a parent **struct** is taken (a class is made
  for the type given, so a child class is fine);
- a method bound to an existing translated routine, and conventions: the
  made functions take the compiler's own;
- receivers that are a field of a struct holding a class (a map variable
  named `game.c` is fine);
- placement was run on MIPS only: the 65816's `jsr` and `jsl` and banks of
  free space are not tried;
- `@inline` on a method.

### Variables, maps and platforms (the author, 2026-12-18)

Written down as they were agreed, a nibble at a time. Source variables are
built (below); the platform map and the annotations are not.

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
  is worked out to those bits when building, and code reads the bits. Portable
  code still cannot write a number with a fraction, or a `Char`'s text.
- **In a machine level function**, `name:Type` on its own line is storage that
  only that function's text names. It takes no value. In portable code it is an
  error: a local there says what it starts with.
- **A patch** `{name: n, what: 'module::var', to: 3}` gives the variable's
  start value in place of the declared one. It takes `name`, `what` and `to`
  only, and is part of the build, not a change listed when applying.
- **Annotations.** A map array of type `Annotated(U8[256], "zero_page")` is a
  range, which nothing else of the map may be in. `x:Annotated(U8, "zero_page")`
  is put in a range that provides every word it asks for, and only there.
- **An unbound helper on the 65816** is placed and called by `jsl`.

**Annotations on the rest: built 2026-12-19.** `@annotate("...", ...)` goes on
a function, method, struct or class, and `Annotated(type, "...", ...)` on a
parameter, a return type, a struct field, a local, a constant (a static one
too) and a variable. Each annotation is a string literal, as `"align(4)"`, the
author's ruling: it is only read when building. They are kept in the tree and
printed back, and change nothing that is built; only a variable's are read, to
pick its range. A constant with no type written cannot be annotated.

**Left:** portable arithmetic that knows about fixed point; naming a source variable in a
patch's `when`.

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
  which gives the range. A variable (or whatever needs a place) then says by
  annotation what it needs there. **Waits on arrays.**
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
  constant. So `x:U8 = 5` without it is a variable with a start value, and
  there is nothing to settle about ROM against RAM here. A data table in a
  routine is a constant array with that decorator. (`@constant()` is decided
  in section 0; not checked here whether it is built.)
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
a list of numbers (`CODES:U8[5] = [0x80, ...]`, a list is now allowed in a
static), one byte for each character in order. With no `CODES` each character's
byte is its place in `CHARS`. Written plainly (text and a list of numbers):
they are read when building, before anything is worked out. Used three ways,
all looked up when building, never at run time: `data("Text", 5, "CAB", 0)`
(a format that starts with a capital names a charset: its text becomes bytes,
numbers stay as written); `imm8(Text("B"))`, or `Text("B")` in any operand
or constant arithmetic of the machine level; and `Text("B")` in portable
code, a `U8`. A character the charset lacks is an error ("cannot be
resolved"), and so is text of more than one character where a number goes. A
name found in more than one module is taken from the caller's own module, or
is an error. **Left:** `Text("CREDITS")` as an array value, arithmetic on a
lookup in an operand (`imm8(Text("A") + 1)`, which the operand rules refuse),
and one character's type (`c:Text = "A"`, with no brackets).

**Typed text: built 2026-12-19.** Where an array of a charset is declared,
quoted text is the list of its characters' bytes: `NAME:Text[] = "CREDITS"` (the
length from the text), `NAME:Text[7] = "CREDITS"` (checked: no padding, no
zero fill), rows as `Text[2][4] = ["ABCD", "EFGH"]`, a static, a struct field's
start value, a local in portable code, and an assignment to a whole local,
map array (`type: Text[3]`) or array field of a map instance. A parameter may be
`Text[2]` or `&Text[]`. After the constants pass the type is `U8` of the same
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

**Left:** a bare array given whole to a function, and saying which bank a
placed array goes in.

### Arrays: the meaning (the author, 2026-12-18; written down before building)

**Decided (the author).**

- **An array is a type, not a place.** `Type[length]` and `Type[]` are written
  wherever a type is: a declaration, a struct field, a map variable's `type:`,
  a constant, a parameter, a result. An array can be declared and assigned
  anywhere anything else can. Anything may be an element, arrays included
  (`U8[3][4]` is 3 elements each a `U8[4]`, so the first index is below 3,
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
  parameter's type (`x:&U8`, `a:&U8[4]`) takes a **reference**: the caller's
  own variable, so a write to it reaches the caller's. The call site says so
  as well and **must**: `f(&x)`. A missing `&` where a reference is taken, or
  one where it is not, is an error. A function is compiled once, so its
  signature says which parameters are addresses; a plain parameter stays a
  value, which keeps the ABI of what the map describes. A reference exists only
  at an interface (a parameter), not in a loose variable, a field or an array:
  an alias local (`r:&U8 = &x`) is refused, as inline use through the
  reference does what is needed. A literal or any other value passed to a
  reference is an error (there is nothing to refer to; declare where the value
  is kept). Arrays follow the same rule: `a:U8[4]` is a copy and `a:&U8[4]` the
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
- **Held:** an array in a module level declaration with a start value and no
  `@constant()` waits on the variable design ("Variables, maps and platforms").

**What the printer writes (the implementer's call).** One layout: `U8[7]`,
`U8[]`, `U8[3][4]`; a list literal as `[0, 1, 2, 3]` on one line, with a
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

**Built so far (2026-12-18, step 1, part one): array fields in structs.**
The lexer reads `[` and `]` (`LBRACKET`, `RBRACKET`, which join lines as
brackets do). A struct field may be `name:Type[n]`, `Type[n][m]` or
`Type[]`, with a list (`[1, 2, 3]`, nested for more dimensions, a comma may
trail, lines may run on) or a fill (`= 7`) as its start value. The tree has
`ASTList` and `ASTField.dims`; layout gives an array field its whole size
(`Slot.size`), its dimensions (`Slot.dims`) and its starting values
(`Slot.values`), `initial()` writes them element by element in the machine's
byte order, and `Name.field` is where its first element is. A list of the
wrong length is an error that says there is no padding and no zero fill; so
are a list at the wrong depth, a length below one, a length left out anywhere
but first or with no list, a `Pad` array, a value that does not fit, and a list
given to what is no array. A type followed by `[` anywhere else (a parameter, a
constant, a local) is not read yet. **Not built:** the subscript in an operand
and its index error, `copy`, arrays as parameters, arrays in portable code,
inference, and the map's `type:`.

**Built so far (2026-12-18, step 1, part two): arrays wherever a type is
written.** A type may now be followed by lengths in a parameter, a result, a
local and a constant (`U8[4]`, `U8[2][2]`, `U8[]`). It is kept as the
text it was written as, and `array_parts("U8[2][2]")` takes it apart (lengths
here are numbers; a struct field's may name a constant). A list is an
expression: `[1, n + 1]`, nested for more dimensions, and a fill is the plain
value (`fill:U8[] = 0`). A constant may be an array (`@constant()` then
`TABLE:U8[3] = [1, 2, 3]`), checked when constants are worked out, used or not:
its length against its list, the depth, each element against the element's
type, a fill with its length known, and a list with no declared type is
refused with "could not be inferred, please declare it". Naming an array
constant as a number is an error that says to write which element. **The
portable level refuses an array** (parameter, result, local or list) with
"not lowered by either compiler yet", so nothing is silently wrong. Still
not built: the subscript (in an expression, as a target and in an operand,
with its index error), `copy`, passing by reference (arrays and, as ruled,
scalar variables), lowering in both compilers, inference, the map's `type:`,
and elements that are text.

**Built so far (2026-12-18, step 1, part three): subscripts.** `name[i]`
is read in an expression, as a target (`a[i] = v`) and in a machine operand,
and nests for arrays of arrays (`g[row][column]`); the tree has `ASTSubscript`
(`base`, `index`, and `name` of the array under all its indexes), and the
printer writes it back as written. When building, an element is worked out
where the array is known then: an element of an array constant is its number
(in an operand, in another constant, and in portable code), and an element of
an array field of a struct is a place: of an instance, `game.physics.force[2]`
is the variable with the field's offset plus the index times the element's
size as its addend; of the struct, `Physics.force[2]` is that offset as a
number. Fewer indexes than lengths give where a row starts (for a field; an
array constant's element must be one number). **An index outside the array is
an `ArrayIndexError`**, which is both a `ValueError` and an `IndexError`, so
nothing that catches either misses it. An index that is not worked out when
building, or a name that is no array known then, is refused with that said.
Portable code refuses any subscript still left (an index known only at run
time, or an array that is a local) with "not lowered by either compiler yet".
**A map variable may be an array (2026-12-18):** `type: U8[7]`, `U16[3][2]`
or `U16[]` in the map (see data-formats.md). The element is an integer, `Bool`,
`Char` or fixed point; the lengths must make the variable's `length`, the first
may be left out and is worked out from it; and `game.table[3]` in source is the
variable's address plus 3 elements, with the same index error. Tested from a real
map file.

**Arrays of structs (2026-12-18):** `type: driver::Voice[3]` in the map. Its
length must be the lengths times the struct's size (the first length may be
left out). A field after an index is read, `voices[2].volume`, and may be
followed by an index of an array field, `voices[1].table[0]` (the tree has
`ASTMember`, in expressions, as a target and in operands). When building, an
element is the variable's address plus index times the struct's size, and a
field adds its offset; an index past the end is the same index error. A field
the struct lacks, an index where no array is and a field where no struct is are
each refused with that said. Tested from real files. Not built: those
lowerings, `copy`, passing by reference and inference.

**Structs in structs (2026-12-18).** A field may be another struct's type,
singly (`main:Voice`), in an array (`backing:Voice[2]`) or in an array of
arrays. Layout takes the struct's size times the lengths, and the initial bytes
come from the held struct's own defaults. Nested names are flattened
(`Channel.main.volume`), and a map instance resolves `game.c.main.pitch`,
`game.c.backing[1].volume` and `game.c.backing[0].table[1]`, with the same index
error. A struct that holds itself, directly or through others, is refused with
the chain (`Ant > Bee > Ant`). **A struct from another module as a field (built, 2026-12-18, as Python does
it: import it, then use it).** `from .voice import Voice` and `main:Voice`, or
`from . import voice` and `backing:voice.Voice[2]`; one not imported is
"not imported". Its parent and the structs it holds are its own module's.
Not built: a parent from another module.

**Lowering, first piece: map arrays (2026-12-18).** An element of an array
in the map, read or written in a portable body, is lowered by both compilers,
with any index: a number (checked against the length when building, and folded
into the address), or any expression worked out when running. The constants
pass notes where the element is (the array's start, the bytes of each step) and
the portable checker writes it out, in a copy of the body, as the access it
means: `load(T, address_of(a) + offset)` for a read, `store(T, ..., v)` for
`a[i] = v`, each run time index as `PointerType(i)` shifted for each bit set
in its step and added. So nothing is new in either compiler: what they do for
a load and a store (random programs, on the trace) is what an element does.
`grid[r][c]` steps a row for the first index. Tested on MIPS I on the trace,
with a lowering to the 65816 checked to lay out. The element must be an
integer; a struct as an element is refused in portable code. A step that is
not a power of two needs its index worked out more than once, so the index
must be a plain expression (a local, a number, arithmetic): a call or another
element in it is refused, with "write it in a local first". **Not built:** a
list or a fill assigned to a map array in portable code, an element of a
struct's array field, `copy`, passing by reference and inference.

**Lowering, second piece: local arrays (2026-12-18).** A local array,
`a:U8[4] = [5, 6, 7, 8]`, `g:U16[2][3] = 0`, or one whose first length is left
out and worked out from its list, lives in the function's frame, in both
compilers (MIPS I: whole slots in a row; 65816: words in a row). Checking
writes it the same way as a map array: `local_address(a)` (a call checking
writes, no word of source) is where it is, and an element is a load or store
at that plus the scaled index, so the compilers add only the address: MIPS
`addiu` from `sp`, the 65816 `tsc` and an add, in bank 0 (the offset moves
with what is pushed at that moment). A list is a store for each element, in
memory order; a fill of 16 elements or fewer is stores, and a longer one a
loop on a counter. An index known when building is checked then, past the end
is the index error. A list of the wrong length or depth is refused (no padding,
no zero fill). **A whole array named as a value** (`b = a`, `f(a)`, `return a`)
is refused with "write which element": passing and copying wait for `copy` and
by-reference. Only arrays of integers are local for now. Tested on both traces
(a list, a fill, a fill as a loop, signed elements, arrays of arrays, run time
and number indexes). **Not built:** an array as a parameter or result, `copy`,
by reference, a fill with no length, and inference.

**Passing by value and by reference (2026-12-18, built as the author ruled
it).** A parameter is a copy unless its type is `&Type`: `x:&U8`, `a:&U8[4]`,
`a:&U8[]`. The call site says so as well and has to: `f(&x)`, `f(&table)`. A
missing `&` where a reference is taken, one where a value is, and a reference
of another element, type or length are each an error saying which. `&` is
written before a variable's name and nothing else (a number, a calculation or
a field is no variable), and a reference is a parameter's type only: `n:&U8 =
1` is refused. In the tree `&name` is a call, `reference_of(name)`, which
cannot be written by hand, and the printer writes it back as `&name`.
**What is passed is an address** in both compilers (two words on the 65816, in
A and X, bank 0 for the stack; one register on MIPS I), whichever way: a
reference is the variable's own, and an array by value is the address of a copy
that the caller makes first (a store for each element, or a loop beyond 16),
so the callee's writes reach only the copy; the callee cannot tell. A scalar
by value stays a value in a register, which is what keeps the ABI of what the
map describes. Inside, a reference scalar is read and written through its
address, with no `*` written, and a reference may be passed on (`g(&x)` where
`x` is a reference). A local scalar whose reference is given away lives in the
frame, as an array of one, since a register has no address, and a parameter
that is one is stored on entry. The variable may be a local, a parameter, a
variable in the map or an array in the map. Tested on the MIPS I trace (a
callee writing a local array, an array of the map and a scalar local through a
reference, a copy leaving the original) and the 65816 trace (an array and a
scalar given in, each with its length stated or left out), and every refusal
through the project's build. `copy` is deleted and the name released.
**The copy is skipped where nobody could tell (built, same day).** An array
given by value is given as it is, with no copy, only when it is the body's own
(a local, or one that was itself given by value: nothing else holds its
address) *and* the callee's body is known and never writes it (no assignment
to it or its elements, no asm, and where it passes it by reference, to a body
that never does either, taken as far as bodies go) *and* no `&` of the same
array is anywhere in the same statement, as that could change it between the
copy and the call. Anything else is copied: an array in the map, one given by
reference (what else runs, an interrupt included, could change it), a callee
that is not a body glorp has (a game function), anything that cannot be shown.
**What is allowed never depends on the skip:** a length that is not known, or a
copy in a condition, is refused whether or not it would have been skipped.
Tested on the code checking writes (a store for each element of a copy, or not,
for each way above) and on the MIPS I trace (the same answers either way).

**Rows, elements and fields (built, same day).** A row of an array of arrays
(`g[1]` of a `U8[2][3]`, a local, one passed in, or the map's) is an argument
by value (copied, or shared as above) or, written `&g[1]`, by reference; an
element is a reference as `&a[2]`, `&table[i]`, `&grid[1][2]`. A row has the
element and the lengths that are left, so `put(g[1])` is checked as a `U8[3]`.
A row anywhere else is "a row, no value". Its index is worked out more than
once (the copy goes by element), so one with a run time index must be plain:
"write it in a local first". A list or a fill may be assigned to a whole array
in the map (`table = [1, 2]`, `grid = 9`), by the same stores a local's are.
The array fields of a struct in the map (`phys.force[i]`, `phys.grid[1][2]`,
`phys.force = 7`, `&phys.force`) are read, written and given on as the map's
own arrays are; their element type is the field's. A list with no type
(`a = [4, 5, 6]`) takes its element type from its first use: given to a
function that takes an array (by value, by `&`, or as a row), or read into a
declared variable; with none, "could not be inferred, please declare it".
Tested on the MIPS I trace.

**Structs and the other element types in portable code (built, same day).**
The map's places are now followed the way the machine level follows them, with
run time indexes as well: a scalar field of an instance (`phys.mode`), an
element of an array of structs and its fields (`voices[i].volume`,
`voices[1].table[j]`, `voices[i].main.volume`), read, written or given by
`&`. A struct as a whole, or an array of structs as one, is still no value
("name a field of it"). A `Bool`, `Char` or fixed point array (a local, a
parameter, the map's or a struct field's) is loaded and stored as the integer
that holds it (`U8`, or the fixed point's integer), so `Bool[3]` and `U8[3]`
are one shape to a call. Portable code has no `Bool`, `Char` or fixed point
scalar, only these arrays. An odd place for a word is the processor's to
refuse (MIPS does not load an unaligned halfword). Still refused: a local
array or parameter of structs, as portable code has no struct value.

**Array results (the author, 2026-12-18): nothing to build.** An array is not
a result; where one can be, an address is what is handed back (the natural way
on these machines), and the likelier use is a reference passed in. To be
revisited when real use shows what is wanted.

**Pointers: what is built.** Decided while building, for the author to
review: the type is written `Pointer[T]` (T an integer, Bool, Char or a
struct); an address becomes a pointer by `to_pointer(T, address)` (like
`load(T, a)`; the word `pointer` was taken by existing code) and a pointer
becomes an address by an integer conversion, `U32(p)`; `*x` on a value makes a
pointer to it (the local is boxed, as for `&`), on a pointer it is a place
(`*p = v`); `p + n` and `p - n` step by the size of the integer pointee;
`==` and `!=` compare pointers; a struct pointer is reached by `p.field`, and
`&*p` passes the pointee by reference. Checked: a number is no pointer, a
pointer is no number, pointees must match at assignments, returns and calls.
Written as the address type underneath (no run time cost). **Limits:** no
pointer in a struct field or map variable, no pointer to a pointer, no `p[i]`,
no `p - q`, no stepping a struct pointer, no pointer to an array; the
pointee type is not checked past an entry that declares only integer
arguments; tried on MIPS only.

**Not built.** *a parent from
another module;* *a skip for what is given by reference or lives in the map*
(it needs what runs alongside, which glorp does not know).

**Order of building.** 1: the type, the literal and the subscript in the
language (lexer, tree, parser, printer), array fields in structs (layout,
offsets, `Name.field`), and a subscript with a constant index in a machine
operand, with the index error. 2: arrays as parameters, by value and by reference. 3: arrays
in portable code (declaring, assigning, indexing with a run time index) in the
two compilers. 4: inference, nested arrays in every place, and the map's `type:`.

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
negative flags); loops, which come after this (inferring them and
defining the basic ones).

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

**Proposed, not agreed: the smallest first step of conditionals.** A
conditional goto written `if <comparison>: goto label` already lowers today,
as it is an `if` holding a `goto`. What is not built is lifting a decoded
branch into that form. The thought was to start with MIPS I, whose `beq` and
`bne` compare two registers and read no flags, and then take the 65816's
`cmp` followed directly by its branch. The author said (2026-12-18) that
building out the whole conditional graph is not wanted yet, so nothing here
is begun; it is written only so it is not lost. Open: how decoded code gets
locals, so a lifted condition for now would name registers and addresses.

## 5. One name for what is the same on every machine

**Wanted.** Consolidated names, such as `add()` for all adds.

- `add(a, b)` is already in the portable level (`intermediate-language.md`,
  "The gap"). What is missing is the rest of the family, and the rule that
  says what each name expands to.
- **Proposed:** write the expansion down before building: for `add`, what it
  does with the carry on each machine (clear it first or not), which operand
  forms it takes (immediate, absolute, long), and what it does with a width
  the machine has no instruction for. The output of a name must be
  predictable from that page.
- **Open:** which names (`sub`, `and`, `or`, `xor`, shifts, compare, `inc`,
  `dec`, `neg`), and whether `asm.adc` and `add` may mix in one function.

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
   table. A `*` for constants is missing (see "Constants, types and choices
   made when building").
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
