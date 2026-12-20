---
description: Declarations, literals and what an array means.
---

# Arrays, pointers and text

## Arrays, declarations, literals (the author, 2026-12-18)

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
- **Constants are marked, not guessed.** `@constant()` ([Types](types.md)) marks a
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

## Arrays: the meaning (the author, 2026-12-18; written down before building)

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
