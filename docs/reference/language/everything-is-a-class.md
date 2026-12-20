---
description: The model behind types, operators and overloading.
---

# Everything is a class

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

## The model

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

## Overloading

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

## Operator names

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

## Order of operations and conditions

**Decided (the author, 2026-12-19).** Precedence is Python's, and parentheses
are needed only to change it. A condition of `if`, `elif` or `while` is in
parentheses, as each term of an `and` or an `or` is, and what a `not` is on
unless it is a name or a call; one name or call alone may go bare. The parser
refuses the rest, and the printer writes them so. (Built.)

## Generics

**Decided.** Generics are internal: glorp's own types, `Array` among them, may
take parameters, and a user's declarations may not. A kind of collection is
added when one is met in real use. Run-time dynamic behaviour, as Python's
lists and dicts have, costs too much for these machines.

## Types and operators (the author, 2026-12-19)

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
