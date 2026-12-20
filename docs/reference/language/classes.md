---
description: Fields, methods, inheritance and layout.
---

# Classes

The rulings below are dated. Where one says `struct`, write `class`: the two were made one on 2026-12-19.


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
- **Why now:** literals (the next item on the running list) want
  non-standard types, such as a text type that owns its charset. Classes
  are what declares such a type.

**Open, to be worked out.**

- [What glorp is for](../../why/purpose.md) ("Wanted: an object-oriented face on the new code") says
  where classes sit relative to translated routines: they wrap them, and
  never replace a translated routine by re-deriving a quirk. That rule stays.

## Which method runs, `Super`, conventions (the author, 2026-12-18)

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
  and are no override (built 2026-12-19, [Everything is a class](everything-is-a-class.md)).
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

## Multiple inheritance (the author, 2026-12-18)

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

## Built (2026-12-18)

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

## Structs

**`struct` is gone (the author, 2026-12-19):** there is one word, `class`, and
a class may have no methods. Fields are written as before. What this section
and the rest of this page say of a struct holds for a class.

**Wanted.** Structs whose data fields go in the order of the definition.

- A field's offset is the sum of the sizes of the fields before it. There is
  no padding that the author did not write.
- A struct gives `SIZE` and an offset for each field, usable in a machine
  operand (`direct(P1 + Player.speed)`), so hand-written offsets go. A struct
  describes RAM, ROM tables, or both: the map says where one is placed.

### Built (2026-12-18)

The language reads, prints and lays out structs as written below, with the
types capitalised (`UInt8`, [Types](types.md), built).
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
| Method | a `def` with `self` first, no `@static` | `my_channel.reset()` | sugar for `reset(my_channel)` (above) |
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
  not: a struct has no methods).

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
