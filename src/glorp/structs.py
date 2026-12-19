"""
Structs: where each field of each struct is, in bytes.

A struct is its fields, each after the one before. A child struct starts
with its parent's whole size and adds its own fields after it, unless a
field says it is packed into a pad of its parent, which puts it inside the
bytes the pad held. Packing never changes the size. See
docs/language-todo.md, "Structs".
"""

from collections.abc import (
    Mapping,
    Sequence,
)
from fractions import Fraction
import math
from typing import (
    Literal,
    NamedTuple,
)

from glorp.constants import WORKED_OUT
from glorp.lexparse.ast import (
    ASTBinaryOperation,
    ASTDecimal,
    ASTField,
    ASTList,
    ASTNode,
    ASTNumber,
    ASTReference,
    ASTClass,
    ASTStruct,
    ASTUnaryOperation,
    BOOL_TYPE,
    field_bytes,
    fixed_parts,
    Operator,
    PAD_TYPE,
)

WIDEST_SHIFT:int = 64
"""
The furthest a number may be shifted left, so that a mistake cannot make a
number too big to hold.
"""


class Slot(NamedTuple):
    """
    Bytes of a struct, a field's or a pad's.

    Fields:
        name: the field's or pad's name
        type: its type; Pad for a pad
        offset: how many bytes from the start of the struct
        size: how many bytes
        owner: the struct that wrote it
        default: the value it starts as, or None for none
        doc: its doc comment, or None
        reserved: whether it is a pad that nothing may be packed into
        dims: for an array, how many elements in each dimension, outermost
              first; empty for a field that is not one. `size` is all of it,
              and `type` is the element's
        values: for an array that starts with values, each element's, in
                order with the last dimension running fastest, else None
        inner: for a field that is a struct, or an array of them, that
               struct's fields (with its parents'), by their offsets from
               the start of one of it; else None. `type` is its name and
               `size` all of it
    """

    name:str
    type:str
    offset:int
    size:int
    owner:str
    default:int|None
    doc:str|None
    reserved:bool
    dims:tuple[int, ...] = ()
    values:tuple[int, ...]|None = None
    inner:"tuple[Slot, ...]|None" = None


class StructLayout(NamedTuple):
    """
    Where everything in a struct is.

    Fields:
        name: the struct's name
        parent: its parent's name, or None
        size: how many bytes it is
        fields: its fields and its parents', by offset
        pads: the bytes still free in its pads, by offset. A pad that
              fields were packed into is what is left of it, which may be
              several pieces of the same name
        doc: its doc comment, or None
    """

    name:str
    parent:str|None
    size:int
    fields:tuple[Slot, ...]
    pads:tuple[Slot, ...]
    doc:str|None


class _Pad:
    """
    A pad as a struct holds it: where it started, and what is packed in it.
    """

    def __init__(
        self,
        name:str,
        owner:str,
        offset:int,
        length:int,
        reserved:bool,
    ) -> None:
        """
        Make a pad with nothing packed in it.

        Args:
            name: its name
            owner: the struct that wrote it
            offset: where it starts in the struct
            length: how many bytes it is
            reserved: whether nothing may be packed into it
        """
        self.name:str = name
        self.owner:str = owner
        self.offset:int = offset
        self.length:int = length
        self.reserved:bool = reserved
        self.taken:list[tuple[int, int]] = []

    def copy(self) -> "_Pad":
        """
        Make another pad that is the same, to be packed into on its own.

        Returns:
            the copy
        """
        ret:_Pad = _Pad(
            self.name,
            self.owner,
            self.offset,
            self.length,
            self.reserved,
        )
        ret.taken = list(self.taken)

        return ret

    def free(self) -> list[tuple[int, int]]:
        """
        List the bytes nothing is packed in.

        Returns:
            the offset and length of each stretch, by offset
        """
        ret:list[tuple[int, int]] = []
        cursor:int = self.offset

        for start, size in sorted(self.taken):
            if (start > cursor):
                ret.append((cursor, start - cursor))

            cursor = start + size

        if (cursor < self.offset + self.length):
            ret.append((cursor, self.offset + self.length - cursor))

        return ret

    def place(
        self,
        size:int,
        at:int|None,
        who:str,
    ) -> int:
        """
        Pack bytes into the pad.

        Args:
            size: how many bytes
            at: how far into the pad as it was written, or None for the
                first place they fit
            who: what is being packed, for an error

        Returns:
            where in the struct the bytes go

        Raises:
            ValueError: when they do not fit, are not wholly inside the pad
                        or are over bytes already packed
        """
        ret:int = -1

        if (at is None):
            for start, length in self.free():
                if ((ret < 0) and (length >= size)):
                    ret = start

            if (ret < 0):
                raise ValueError(
                    f"{who} is {size} bytes and no stretch of {self.name} " +
                    f"is that long: {self._describe()}"
                )
        else:
            ret = self.offset + at
            self._check_inside(ret, size, who)

        self.taken.append((ret, size))

        return ret

    def _check_inside(self, start:int, size:int, who:str) -> None:
        """
        Say whether bytes are wholly inside the pad and free.

        Args:
            start: where they start in the struct
            size: how many there are
            who: what is being packed, for an error

        Raises:
            ValueError: when they are not
        """
        end:int = self.offset + self.length

        if ((start < self.offset) or (start + size > end)):
            raise ValueError(
                f"{who} at {start - self.offset} for {size} bytes is not " +
                f"wholly inside {self.name}, which is {self.length} bytes"
            )

        for other, length in self.taken:
            if ((start < other + length) and (other < start + size)):
                raise ValueError(
                    f"{who} at {start - self.offset} is over bytes of " +
                    f"{self.name} that are taken: {self._describe()}"
                )

    def _describe(self) -> str:
        """
        Say what is free in the pad.

        Returns:
            the free stretches as text, or that none is
        """
        ret:str = "nothing is free"
        stretches:list[str] = []

        for start, length in self.free():
            stretches.append(f"{length} at {start - self.offset}")

        if (len(stretches) > 0):
            ret = "free are " + ", ".join(stretches)

        return ret


class _State:
    """
    A struct as it is built: its fields and pads so far and its size.
    """

    def __init__(self) -> None:
        """
        Make an empty struct.
        """
        self.fields:list[Slot] = []
        self.pads:dict[str, _Pad] = {}
        self.size:int = 0

    def copy(self) -> "_State":
        """
        Make another that is the same, to be built on for a child.

        Returns:
            the copy
        """
        ret:_State = _State()
        ret.fields = list(self.fields)
        ret.size = self.size

        for name, pad in self.pads.items():
            ret.pads[name] = pad.copy()

        return ret

    def has(self, name:str) -> bool:
        """
        Say whether a field or a pad has a name.

        Args:
            name: the name

        Returns:
            True if one does
        """
        ret:bool = (name in self.pads)

        for field in self.fields:
            if (field.name == name):
                ret = True

        return ret


def layouts(
    structs:Sequence[ASTStruct],
    constants:Mapping[str, int]|None=None,
    foreign:Mapping[str, ASTStruct]|None=None,
) -> dict[str, StructLayout]:
    """
    Work out where everything is in each struct.

    Args:
        structs: the structs, every parent among them
        constants: the value of each constant a length, size, offset or
                   value is worked out of, by name
        foreign: the structs of other modules, each by its full name, which
                 a field may be of; one is laid out only where a field is of
                 it, and is then among the result under that name

    Returns:
        each struct's layout, by its name

    Raises:
        ValueError: when a struct is defined twice, a parent is not among
                    them or is its own ancestor, a name is used twice in a
                    struct and its parents, a field is packed into what is
                    not there, is reserved, does not fit or is over another,
                    a value does not fit its type, or the size a struct says
                    it is is not the size it comes to
    """
    by_name:dict[str, ASTStruct] = dict(foreign or {})
    built:dict[str, tuple[_State, ASTStruct]] = {}
    ret:dict[str, StructLayout] = {}

    for struct in structs:
        if (struct.name in by_name):
            raise ValueError(f"{struct.name} is defined twice")

        by_name[struct.name] = struct

    for struct in structs:
        _build(struct.name, by_name, built, constants or {}, [])

    for name, (state, struct) in built.items():
        ret[name] = _frozen(state, struct)

    return ret


def offsets(layout:StructLayout) -> dict[str, int]:
    """
    Name where each field of a struct is, as `Channel.duty`.

    Args:
        layout: the struct's layout

    Returns:
        each field's offset, by the struct's name, a dot and the field's
    """
    ret:dict[str, int] = {}

    _name_fields(ret, layout.name, 0, layout.fields)

    return ret


def _name_fields(
    into:dict[str, int],
    prefix:str,
    base:int,
    fields:Sequence[Slot],
) -> None:
    """
    Name where each field is, and each field of a field that is a struct.

    Args:
        into: the names so far, which this adds to
        prefix: what each name starts with
        base: where the struct these are of starts
        fields: the fields
    """
    for field in fields:
        into[f"{prefix}.{field.name}"] = base + field.offset

        # A struct held once is named all the way down; in an array, by index.
        if ((field.inner is not None) and (len(field.dims) == 0)):
            _name_fields(
                into,
                f"{prefix}.{field.name}",
                base + field.offset,
                field.inner,
            )


def initial(
    layout:StructLayout,
    byteorder:Literal["little", "big"]="little",
) -> bytes:
    """
    Make the bytes of a struct as it starts: each field its value, or zero,
    and every pad zero.

    Args:
        layout: the struct's layout
        byteorder: "little" or "big", for fields of more than a byte

    Returns:
        the struct's bytes
    """
    ret:bytearray = bytearray(layout.size)

    _write_fields(ret, 0, layout.fields, byteorder)

    return bytes(ret)


def _write_fields(
    ret:bytearray,
    base:int,
    fields:Sequence[Slot],
    byteorder:Literal["little", "big"],
) -> None:
    """
    Write the bytes a struct's fields start as.

    Args:
        ret: the bytes, which this writes into
        base: where the struct starts
        fields: its fields
        byteorder: "little" or "big", for fields of more than a byte
    """
    for field in fields:
        if (field.inner is not None):
            count:int = math.prod(field.dims)
            each_struct:int = field.size // count

            for number in range(count):
                _write_fields(
                    ret,
                    base + field.offset + (number * each_struct),
                    field.inner,
                    byteorder,
                )
        elif (field.values is not None):
            each:int = field.size // len(field.values)

            for number, value in enumerate(field.values):
                at:int = base + field.offset + (number * each)
                held:int = value % (1 << (8 * each))
                ret[at:at + each] = held.to_bytes(each, byteorder)
        elif (field.default is not None):
            start:int = base + field.offset
            held = field.default % (1 << (8 * field.size))
            ret[start:start + field.size] = held.to_bytes(
                field.size,
                byteorder,
            )


def _build(
    name:str,
    by_name:Mapping[str, ASTStruct],
    built:dict[str, tuple[_State, ASTStruct]],
    constants:Mapping[str, int],
    chain:list[str],
) -> _State:
    """
    Build a struct, and its parents first.

    Args:
        name: the struct's name
        by_name: every struct
        built: the structs built so far, which this adds to
        constants: the constants a value is worked out of
        chain: the structs being built, for a parent that is its own
               ancestor

    Returns:
        the struct as it is built

    Raises:
        ValueError: as `layouts` says
    """
    struct:ASTStruct = by_name[name]
    ret:_State = _State()

    if (name in built):
        ret = built[name][0]
    else:
        if (name in chain):
            raise ValueError(
                f"{name} is its own ancestor: {' > '.join([*chain, name])}"
            )

        for number, base in enumerate(struct.bases):
            if (base not in by_name):
                raise ValueError(
                    f"{name} is a child of {base}, which is no struct"
                )

            if (
                (isinstance(by_name[base], ASTClass)) and
                (not isinstance(struct, ASTClass))
            ):
                raise ValueError(
                    f"{name} is a struct and {base} is a class: a struct " +
                    "may not inherit from a class, make it a class"
                )

            held:_State = _build(
                base,
                by_name,
                built,
                constants,
                [*chain, name],
            )

            if (number == 0):
                # Its offsets hold, so it is taken as it is.
                ret = held.copy()
            else:
                _place_base(ret, base, held)

        for field in struct.fields:
            _add(ret, struct, field, constants, by_name, built, chain)

        built[name] = (ret, struct)
        _check_size(ret, struct, constants)

    return ret


def _place_base(state:_State, name:str, held:_State) -> None:
    """
    Put a later base of a class after what is there, as it is built: its
    fields and pads move on by the size so far. A name that is already taken
    is written with the base's name in front, as `Other.pitch`, so the first
    base's is the one the plain name means.

    Args:
        state: the class so far, which this adds to
        name: the base
        held: the base as it is built
    """
    shift:int = state.size

    for slot in held.fields:
        written:str = slot.name

        if (state.has(written)):
            written = f"{name}.{written}"

        state.fields.append(slot._replace(
            name=written,
            offset=slot.offset + shift,
        ))

    for pad_name, pad in held.pads.items():
        written = pad_name

        if (state.has(written)):
            written = f"{name}.{written}"

        moved:_Pad = _Pad(
            written,
            pad.owner,
            pad.offset + shift,
            pad.length,
            pad.reserved,
        )
        moved.taken = [(start + shift, size) for start, size in pad.taken]
        state.pads[written] = moved

    state.size += held.size


def _add(
    state:_State,
    struct:ASTStruct,
    field:ASTField,
    constants:Mapping[str, int],
    by_name:Mapping[str, ASTStruct],
    built:dict[str, tuple[_State, ASTStruct]],
    chain:list[str],
) -> None:
    """
    Add a field to a struct as it is built.

    Args:
        state: the struct so far
        struct: the struct the field is of
        field: the field
        constants: the constants a value is worked out of
        by_name: every struct
        built: the structs built so far
        chain: the structs being built, for one that holds itself

    Raises:
        ValueError: as `layouts` says
    """
    who:str = f"{struct.name}.{field.name}"

    if (state.has(field.name)):
        raise ValueError(
            f"{who}: the name is already used in {struct.name} or its parents"
        )

    if (field.type == PAD_TYPE):
        _add_pad(state, struct, field, constants, who)
    else:
        size:int = field_bytes(field.type) or 1
        default:int|None = None
        dims:tuple[int, ...] = ()
        values:tuple[int, ...]|None = None
        inner:tuple[Slot, ...]|None = None

        if (field_bytes(field.type) is None):
            # A charset's array is bytes by the time it is laid out, so this
            # holds a struct.
            if (field.default is not None):
                raise ValueError(
                    f"{who} is a {field.type}, which takes no value of its " +
                    "own: its fields have theirs"
                )

            inside:_State = _inner(
                struct, field, constants, by_name, built, chain, who,
            )
            size = inside.size
            inner = tuple(inside.fields)

        if (len(field.dims) > 0):
            dims, values = _array(field, constants, who)
            size *= math.prod(dims)
        else:
            default = _default(field, constants, who)

        offset:int = state.size

        if (field.pack_into is None):
            state.size += size
        else:
            offset = _packed(state, struct, field, size, constants, who)

        state.fields.append(Slot(
            field.name,
            field.type,
            offset,
            size,
            struct.name,
            default,
            field.doc,
            False,
            dims,
            values,
            inner,
        ))


def _inner(
    struct:ASTStruct,
    field:ASTField,
    constants:Mapping[str, int],
    by_name:Mapping[str, ASTStruct],
    built:dict[str, tuple[_State, ASTStruct]],
    chain:list[str],
    who:str,
) -> _State:
    """
    Build the struct that a field is of.

    Args:
        struct: the struct the field is of
        field: the field
        constants: the constants a value is worked out of
        by_name: every struct
        built: the structs built so far
        chain: the structs being built
        who: the field's name, for an error

    Returns:
        the struct as it is built

    Raises:
        ValueError: when there is no such struct, or it holds the struct it
                    is a field of, however far down
    """
    if (field.type not in by_name):
        raise ValueError(
            f"{who} is a {field.type}, which is no struct of this module"
        )

    if ((field.type == struct.name) or (field.type in chain)):
        raise ValueError(
            f"{who} holds a {field.type}, which holds it: " +
            " > ".join([*chain, struct.name, field.type])
        )

    ret:_State = _build(
        field.type, by_name, built, constants, [*chain, struct.name],
    )

    return ret


def _add_pad(
    state:_State,
    struct:ASTStruct,
    field:ASTField,
    constants:Mapping[str, int],
    who:str,
) -> None:
    """
    Add a pad to the end of a struct as it is built.

    Args:
        state: the struct so far
        struct: the struct the pad is of
        field: the pad
        constants: the constants its length is worked out of
        who: its name, for an error

    Raises:
        ValueError: when its length is not above zero
    """
    length:int = _number(field.length, constants, who)

    if (length < 1):
        raise ValueError(f"{who} is {length} bytes: a pad is at least one")

    state.pads[field.name] = _Pad(
        field.name,
        struct.name,
        state.size,
        length,
        field.reserved,
    )
    state.size += length


def _packed(
    state:_State,
    struct:ASTStruct,
    field:ASTField,
    size:int,
    constants:Mapping[str, int],
    who:str,
) -> int:
    """
    Pack a field into a pad of the struct's parents.

    Args:
        state: the struct so far
        struct: the struct the field is of
        field: the field, which says its pad
        size: how many bytes it is
        constants: the constants its offset is worked out of
        who: its name, for an error

    Returns:
        where in the struct it goes

    Raises:
        ValueError: when there is no such pad, it is the struct's own or is
                    reserved, or the field does not fit
    """
    name:str = field.pack_into or ""
    pad:_Pad|None = state.pads.get(name)
    at:int|None = None

    if (pad is None):
        raise ValueError(
            f"{who} is packed into {name}, which is no pad of " +
            f"{struct.name}'s parents"
        )

    if (pad.owner == struct.name):
        raise ValueError(
            f"{who} is packed into {name}, which {struct.name} wrote: " +
            "a struct packs into its parents' pads"
        )

    if (pad.reserved):
        raise ValueError(
            f"{who} is packed into {name}, which is @reserved by {pad.owner}"
        )

    if (field.offset is not None):
        at = _number(field.offset, constants, who)

    return pad.place(size, at, who)


def _default(
    field:ASTField,
    constants:Mapping[str, int],
    who:str,
) -> int|None:
    """
    Work out the value a field starts as.

    Args:
        field: the field
        constants: the constants it is worked out of
        who: the field's name, for an error

    Returns:
        the value, as the whole number held in the field's bytes, or None
        when it has none

    Raises:
        ValueError: when it does not fit the type
    """
    ret:int|None = None

    if (field.default is not None):
        ret = _value(field.type, field.default, constants, who)

    return ret


def _value(
    type_:str,
    node:ASTNode,
    constants:Mapping[str, int],
    who:str,
) -> int:
    """
    Work out one value of a type, as the whole number its bytes hold.

    Args:
        type_: the type, an element's for an array
        node: what it is worked out of
        constants: the constants it is worked out of
        who: what has it, for an error

    Returns:
        the number

    Raises:
        ValueError: when it does not fit the type
    """
    parts:tuple[str, int]|None = fixed_parts(type_)
    ret:int = 0

    if ((parts is not None) and (isinstance(node, ASTDecimal))):
        exact:Fraction = node.value * (1 << parts[1])

        if (exact.denominator != 1):
            raise ValueError(
                f"{who} is {node.value}, which {type_} cannot hold exactly"
            )

        ret = int(exact)
    else:
        ret = _number(node, constants, who)

    held:str = type_

    if (parts is not None):
        held = parts[0]

    _check_fits(ret, held, who)

    return ret


def _array(
    field:ASTField,
    constants:Mapping[str, int],
    who:str,
) -> tuple[tuple[int, ...], tuple[int, ...]|None]:
    """
    Work out an array field's lengths and the values it starts as.

    Args:
        field: the field, with lengths
        constants: the constants they and the values are worked out of
        who: the field's name, for an error

    Returns:
        how many elements in each dimension, outermost first, and each
        element's value in order (the last dimension running fastest), or None
        for none

    Raises:
        ValueError: when a length is below one, a list has more or fewer
                    elements than the length says (an index error), a value
                    is a list where a number goes or the reverse, or a value
                    does not fit the type
    """
    counts:list[int|None] = []

    for dim in field.dims:
        if (dim is None):
            counts.append(None)
        else:
            count:int = _number(dim, constants, who)

            if (count < 1):
                raise ValueError(
                    f"{who} has {count} elements: an array has at least one"
                )

            counts.append(count)

    values:list[int] = []

    if (isinstance(field.default, ASTList)):
        _flatten(
            field.default, counts, 0, field.type, constants, who, values,
        )
    elif (field.default is not None):
        number:int = _value(field.type, field.default, constants, who)
        values = [number] * math.prod(count or 0 for count in counts)

    shape:tuple[int, ...] = tuple(count or 0 for count in counts)
    ret:tuple[tuple[int, ...], tuple[int, ...]|None] = (
        shape,
        tuple(values) if (field.default is not None) else None,
    )

    return ret


def _flatten(
    node:ASTList,
    counts:list[int|None],
    depth:int,
    type_:str,
    constants:Mapping[str, int],
    who:str,
    into:list[int],
) -> None:
    """
    Check a list against the lengths it is for, and add its values in order.

    Args:
        node: the list
        counts: how many elements each dimension has; a first one that is
                None is set to what the list has
        depth: which dimension the list is
        type_: the element's type
        constants: the constants the values are worked out of
        who: what has the list, for an error
        into: the values so far, added to

    Raises:
        ValueError: as `_array` says
    """
    wanted:int|None = counts[depth]

    if (wanted is None):
        counts[depth] = len(node.elements)
    elif (wanted != len(node.elements)):
        raise ValueError(
            f"{who} has {len(node.elements)} elements written and a length " +
            f"of {wanted}: there is no padding and no zero fill"
        )

    inner:bool = (depth + 1 < len(counts))

    for element in node.elements:
        if (inner != isinstance(element, ASTList)):
            raise ValueError(
                f"{who} is {len(counts)} dimensions, and a list is written " +
                "to a different depth"
            )

        if (isinstance(element, ASTList)):
            _flatten(
                element, counts, depth + 1, type_, constants, who, into,
            )
        else:
            into.append(_value(type_, element, constants, who))


def _check_fits(value:int, type_:str, who:str) -> None:
    """
    Say whether a whole number fits in a type.

    Args:
        value: the number
        type_: an integer, bool or char type
        who: what has the value, for an error

    Raises:
        ValueError: when it does not
    """
    bits:int = 8 * (field_bytes(type_) or 1)
    lowest:int = 0
    highest:int = (1 << bits) - 1

    if (type_.startswith("S")):
        lowest = -(1 << (bits - 1))
        highest = (1 << (bits - 1)) - 1

    if (type_ == BOOL_TYPE):
        highest = 1

    if ((value < lowest) or (value > highest)):
        raise ValueError(
            f"{who} is {value}, which {type_} cannot hold " +
            f"({lowest} to {highest})"
        )


def _number(
    node:ASTNode|None,
    constants:Mapping[str, int],
    who:str,
) -> int:
    """
    Work out a whole number from numbers and constants.

    Args:
        node: what it is worked out of
        constants: the value of each constant, by name
        who: what has it, for an error

    Returns:
        the number

    Raises:
        ValueError: when it names a constant that is not given or is not
                    whole, or is shifted too far
    """
    ret:int = 0

    match node:
        case ASTNumber():
            ret = node.value
        case ASTReference():
            if (node.name not in constants):
                raise ValueError(
                    f"{who} names {node.name}, which is no constant given"
                )

            ret = constants[node.name] + node.addend
        case ASTUnaryOperation():
            ret = _unary(node, constants, who)
        case ASTBinaryOperation():
            ret = _binary(node, constants, who)
        case _:
            raise ValueError(f"{who} is not worked out of whole numbers")

    return ret


def _unary(
    node:ASTUnaryOperation,
    constants:Mapping[str, int],
    who:str,
) -> int:
    """
    Work out ~ or - of a number.

    Args:
        node: the operation
        constants: the value of each constant, by name
        who: what has it, for an error

    Returns:
        the number

    Raises:
        ValueError: as `_number` says
    """
    value:int = _number(node.operand, constants, who)
    ret:int = ~value

    if (node.operator == Operator.SUBTRACT):
        ret = -value

    return ret


def _binary(
    node:ASTBinaryOperation,
    constants:Mapping[str, int],
    who:str,
) -> int:
    """
    Work out arithmetic on two numbers.

    Args:
        node: the operation
        constants: the value of each constant, by name
        who: what has it, for an error

    Returns:
        the number

    Raises:
        ValueError: as `_number` says
    """
    left:int = _number(node.left, constants, who)
    right:int = _number(node.right, constants, who)

    if (node.operator not in WORKED_OUT):
        raise ValueError(
            f"{who} uses {node.operator.value}, which is no arithmetic"
        )

    if ((node.operator == Operator.SHIFT_LEFT) and (right > WIDEST_SHIFT)):
        raise ValueError(f"{who} shifts left by {right}, past {WIDEST_SHIFT}")

    ret:int = WORKED_OUT[node.operator](left, right)

    return ret


def _check_size(
    state:_State,
    struct:ASTStruct,
    constants:Mapping[str, int],
) -> None:
    """
    Check a struct is the size it says.

    Args:
        state: the struct, built
        struct: its text
        constants: the constants its size is worked out of

    Raises:
        ValueError: when it says a size and is another
    """
    if (struct.size is not None):
        said:int = _number(struct.size, constants, f"@size of {struct.name}")

        if (said != state.size):
            raise ValueError(
                f"{struct.name} is {state.size} bytes, and says it is {said}"
            )


def _frozen(state:_State, struct:ASTStruct) -> StructLayout:
    """
    Make the layout of a struct that is built.

    Args:
        state: the struct, built
        struct: its text

    Returns:
        its layout
    """
    pads:list[Slot] = []

    for pad in state.pads.values():
        for start, length in pad.free():
            pads.append(Slot(
                pad.name,
                PAD_TYPE,
                start,
                length,
                pad.owner,
                None,
                None,
                pad.reserved,
            ))

    ret:StructLayout = StructLayout(
        struct.name,
        struct.parent,
        state.size,
        tuple(sorted(state.fields, key=lambda slot:slot.offset)),
        tuple(sorted(pads, key=lambda slot:slot.offset)),
        struct.doc,
    )

    return ret
