"""
The site action: one instruction, or a few, changed in place in code glorp
does not own.

A site names a place, the instructions expected there (decoded under the
state it says, never compared as bytes), and one change. The change is
never longer than what it covers, and what it leaves is padded with nop.
See docs/why/actions.md, "Actions". Built for the 65816.
"""

from collections.abc import Mapping
from typing import (
    Any,
    NamedTuple,
    TypedDict,
)

from glorp import (
    fields,
    names,
)
from glorp.address import (
    Address,
    AddressRange,
)
from glorp.contract import (
    Platform,
    Read,
)
from glorp.isa.w65816.definitions import (
    CONDITIONAL,
    Definition,
    Takes,
)

SITE_KEYS:tuple[str, ...] = (
    "address",
    "bank",
    "byte",
    "change",
    "expect",
    "goes_to",
    "label",
    "returns",
    "state",
    "to",
    "value",
)
"""
What a site may say.
"""

CHANGES:tuple[str, ...] = (
    "always",
    "byte",
    "call",
    "hook",
    "load",
    "no_op",
    "operand",
    "retarget",
    "return",
    "track",
)
"""
Each change a site can make.
"""

NEEDS_TO:tuple[str, ...] = ("call", "hook", "operand", "retarget")
"""
The changes that name a place to go to or to name.
"""

LOADS:dict[str, str] = {
    "adc": "m",
    "and": "m",
    "cmp": "m",
    "eor": "m",
    "lda": "m",
    "ldx": "x",
    "ldy": "x",
    "ora": "m",
    "sbc": "m",
}
"""
What a load change takes, and the flag that says the number's width. They
are the instructions that read an address and have a form that takes a
number in its place.
"""

RETURNS:tuple[str, ...] = ("rts", "rtl")
"""
The returns a site may put.
"""


class Site(TypedDict):
    """
    One site, as a patch says it.

    Keys:
        address: where it starts
        facts: the state it is decoded in, or None
        expect: each instruction's mnemonic, in order
        goes_to: where each jump, call or branch among them goes, in
                 order; empty when none does
        change: what is done
        to: where a call, hook, jump or operand goes, or None
        value: a load's number, or the name of a setting, or a byte's
               new value, or None
        byte: the byte a byte change expects, or None
        returns: rts or rtl, for a return, or None to take it from the
                 function it is in
        label: the source name its exits are named under, or None
        where: where it was written
    """

    address:Address
    facts:dict[str, int]|None
    expect:list[str]
    goes_to:list[Address]
    change:str
    to:Address|None
    value:int|str|None
    byte:int|None
    returns:str|None
    label:str|None
    where:str


class Found(NamedTuple):
    """
    One instruction where a site expects it.

    Attributes:
        address: where it starts
        length: how long it is
        definition: what it is
        operand: its operand's bytes
        state: the state it is in
        goes_to: where it says it goes, or None
    """

    address:Address
    length:int
    definition:Definition
    operand:bytes
    state:Any
    goes_to:Address|None


class Planned(NamedTuple):
    """
    What a site will write.

    Attributes:
        span: what it covers
        code: its new bytes, as long as that
        next: the address after what it covers
        target: where a branch it covers went, or None
    """

    span:AddressRange
    code:bytes
    next:Address
    target:Address|None


def read_site(
    block:dict[Any, Any],
    where:str,
    platform:Platform,
    symbols:Mapping[str, Address],
) -> Site:
    """
    Read a patch's site.

    Args:
        block: the site
        where: where it was written
        platform: the machine
        symbols: the names known, by name in source

    Returns:
        it

    Raises:
        LookupError: when it names what is not there
        NotImplementedError: off the 65816
        ValueError: when it is misshapen
    """
    if (platform.instruction_set.name != "w65816"):
        raise NotImplementedError(f"{where}: sites are built for the 65816")

    fields.known_keys(block, SITE_KEYS, where)
    change:str = fields.text(fields.needed(block, "change", where), where)

    if (change not in CHANGES):
        raise ValueError(
            f"{where}: {change!r} is no change. They are " + ", ".join(CHANGES)
        )

    expect:list[str] = []
    byte:int|None = None

    if (change == "byte"):
        byte = fields.number(fields.needed(block, "byte", where), where)
    else:
        for mnemonic in _listed(fields.needed(block, "expect", where)):
            expect.append(fields.text(mnemonic, where).lower())

    to:Address|None = None
    bank:str|None = None

    if ("bank" in block):
        bank = fields.text(block["bank"], f"{where}, bank")

    if (change in NEEDS_TO):
        to = _place(
            fields.needed(block, "to", where),
            where,
            platform,
            symbols,
            bank,
        )

    goes_to:list[Address] = []

    if ("goes_to" in block):
        for each in _listed(block["goes_to"]):
            goes_to.append(_place(each, where, platform, symbols, bank))

    ret:Site = Site(
        address=platform.address(
            fields.number(fields.needed(block, "address", where), where),
            bank=bank,
        ),
        facts=_facts(block, where),
        expect=expect,
        goes_to=goes_to,
        change=change,
        to=to,
        value=_value(block, change, where),
        byte=byte,
        returns=_returns(block, where),
        label=_label(block, where),
        where=where,
    )

    return ret

def found(site:Site, instruction_set:Any, read:Read) -> list[Found]:
    """
    Decode what a site expects, and check that it is there.

    Args:
        site: the site
        instruction_set: the 65816
        read: reads code as it now is

    Returns:
        each instruction, in order

    Raises:
        ValueError: when what is there is not what is expected
    """
    ret:list[Found] = []
    here:Address = site["address"]
    state:Any = instruction_set.initial_state(site["facts"])
    where:str = site["where"]

    for mnemonic in site["expect"]:
        held:bytes|None = _bytes_at(read, here, instruction_set.longest)

        if (held is None):
            raise ValueError(f"{where}: {here} cannot be read")

        # What the state does not say is asked for, never guessed.
        try:
            node, length = instruction_set.decode(
                held,
                here,
                state,
                lambda _: None,
            )
        except LookupError as error:
            raise ValueError(f"{where}: {error}") from error

        if (node.mnemonic != mnemonic):
            raise ValueError(
                f"{where}: expects {mnemonic} at {here}, and " +
                f"{node.mnemonic} is there"
            )

        ret.append(Found(
            address=here,
            length=length,
            definition=instruction_set.registry.find(held[0]),
            operand=held[1:length],
            state=state,
            goes_to=_goes_to(instruction_set, read, here, length),
        ))
        state = instruction_set.next_state(node, state)
        here = here.plus(length)

    _check_goes_to(site, ret)

    return ret

def plan(
    site:Site,
    platform:Platform,
    read:Read,
    settings:Mapping[str, int],
    returns:str|None,
) -> Planned:
    """
    Work out what a site will write, after checking what is there.

    Args:
        site: the site
        platform: the machine
        read: reads code as it now is
        settings: the values a build was given, by name
        returns: how the function the site is in returns, or None

    Returns:
        what it will write

    Raises:
        ValueError: when what is there is not what is expected, or the
                    change does not fit or cannot be made
    """
    ret:Planned|None = None

    if (site["change"] == "byte"):
        ret = _byte(site, read)
    else:
        isa:Any = platform.instruction_set
        taken:list[Found] = found(site, isa, read)
        start:Address = site["address"]
        end:Address = taken[-1].address.plus(taken[-1].length)
        covered:int = end.offset - start.offset
        new:bytes = _changed(site, platform, taken, settings, returns, read)

        if (len(new) > covered):
            raise ValueError(
                f"{site['where']}: the change is {len(new)} bytes and " +
                f"covers {covered}, so it is {len(new) - covered} bytes " +
                "short. A site is strictly in place"
            )

        nop:int = isa.registry.named("nop", None).opcode
        target:Address|None = None

        for instruction in taken:
            if (instruction.definition.takes == Takes.RELATIVE):
                target = instruction.goes_to

        ret = Planned(
            span=AddressRange(start, end.offset),
            code=new + bytes((nop,)) * (covered - len(new)),
            next=end,
            target=target,
        )

    return ret

def _changed(
    site:Site,
    platform:Platform,
    taken:list[Found],
    settings:Mapping[str, int],
    returns:str|None,
    read:Read,
) -> bytes:
    """
    Make the bytes a change puts, before padding.

    Args:
        site: the site
        platform: the machine
        taken: what it covers
        settings: the values a build was given
        returns: how the function it is in returns, or None
        read: reads code as it now is

    Returns:
        them

    Raises:
        ValueError: when the change cannot be made to what is there
    """
    isa:Any = platform.instruction_set
    first:Found = taken[0]
    where:str = site["where"]
    ret:bytes = b""

    match site["change"]:
        case "no_op":
            ret = b""
        case "track":
            held:bytes|None = read(AddressRange(
                site["address"],
                taken[-1].address.offset + taken[-1].length,
            ))
            ret = held or b""
        case "return":
            kind:str|None = site["returns"] or returns

            if (kind is None):
                raise ValueError(
                    f"{where}: say returns: rts or rtl, as the site is in " +
                    "no function whose convention says"
                )

            ret = bytes((isa.registry.named(kind, None).opcode,))
        case "always":
            _single(site, taken, CONDITIONAL, "a conditional branch")
            ret = bytes((isa.registry.named("bra", "relative").opcode,))
            ret += first.operand
        case "load":
            ret = _load(site, isa, first, settings)
        case "hook":
            ret = bytes((isa.registry.named("jml", "long").opcode,))
            ret += site["to"].offset.to_bytes(3, "little")
        case "retarget":
            _single(site, taken, frozenset(("jmp", "jsr")), "a jmp or jsr")
            ret = _retarget(site, isa, first)
        case "call":
            _single(site, taken, frozenset(("jsr", "jsl")), "a call")
            ret = _call(site, first)
        case "operand":
            ret = _operand(site, platform, first)
        case _:
            raise ValueError(f"{where}: {site['change']} is not built")

    return ret

def _single(
    site:Site,
    taken:list[Found],
    allowed:frozenset[str],
    said:str,
) -> None:
    """
    Refuse a change of one instruction made to another, or to several.

    Args:
        site: the site
        taken: what it covers
        allowed: the mnemonics it may be
        said: how to say them

    Raises:
        ValueError: when it is not one such
    """
    if ((len(taken) != 1) or (taken[0].definition.mnemonic not in allowed)):
        raise ValueError(
            f"{site['where']}: a {site['change']} change is made to one " +
            f"instruction, {said}"
        )

def _load(
    site:Site,
    isa:Any,
    first:Found,
    settings:Mapping[str, int],
) -> bytes:
    """
    Make a load of a number where a load from an address was, or put
    another number in a load of one.

    Args:
        site: the site
        isa: the 65816
        first: the load
        settings: the values a build was given

    Returns:
        the new instruction

    Raises:
        ValueError: when it is no load, its width is not known, or the
                    number does not fit
    """
    where:str = site["where"]
    mnemonic:str = first.definition.mnemonic

    if (
        (mnemonic not in LOADS) or
        (first.definition.takes not in (
            Takes.ABSOLUTE,
            Takes.LONG,
            Takes.VALUE,
        ))
    ):
        raise ValueError(
            f"{where}: a load change is made to " +
            ", ".join(sorted(LOADS)) +
            " from an address, or of a number"
        )

    opcode:int = first.definition.opcode
    width:int = len(first.operand)

    if (first.definition.takes != Takes.VALUE):
        # From an address: the number's width is the flag's.
        flag:int|None = getattr(first.state, LOADS[mnemonic])

        if (flag is None):
            raise ValueError(
                f"{where}: how wide {mnemonic}'s number is depends on " +
                f"{LOADS[mnemonic]}, which is not known. Say it in state"
            )

        width = 2 - flag
        opcode = isa.registry.named(mnemonic, "imm").opcode

    number:int = _setting(site, settings)

    if ((number < 0) or (number >= (1 << (8 * width)))):
        raise ValueError(f"{where}: {number:#x} is not {width} bytes")

    ret:bytes = bytes((opcode,))
    ret += number.to_bytes(width, "little")

    return ret

def _retarget(site:Site, isa:Any, first:Found) -> bytes:
    """
    Point a jmp somewhere else in its bank, or make a jsr a jmp there (so
    that what it called is skipped).

    Args:
        site: the site
        isa: the 65816
        first: the instruction

    Returns:
        a jmp, with its new operand

    Raises:
        ValueError: when where it is to go is in another bank
    """
    opcode:int = first.definition.opcode

    if (first.definition.mnemonic == "jsr"):
        opcode = isa.registry.named("jmp", "absolute").opcode

    ret:bytes = _in_bank(site, first, "jumps", opcode)

    return ret

def _in_bank(
    site:Site,
    first:Found,
    does:str,
    opcode:int|None=None,
) -> bytes:
    """
    Point an instruction in the program bank somewhere else in its bank.

    Args:
        site: the site
        first: the instruction
        does: what it does, to say
        opcode: the opcode to write, or None to keep the instruction's

    Returns:
        it, with its new operand

    Raises:
        ValueError: when where it is to go is in another bank
    """
    to:Address = site["to"]

    if ((to.offset >> 16) != (first.address.offset >> 16)):
        raise ValueError(
            f"{site['where']}: {first.definition.mnemonic} {does} within " +
            f"its own bank, and {to} is in another"
        )

    if (opcode is None):
        opcode = first.definition.opcode

    ret:bytes = bytes((opcode,))
    ret += (to.offset & 0xFFFF).to_bytes(2, "little")

    return ret

def _call(site:Site, first:Found) -> bytes:
    """
    Point a call somewhere else.

    Args:
        site: the site
        first: the call

    Returns:
        it, with its new operand
    """
    ret:bytes = b""

    if (first.definition.takes == Takes.LONG):
        ret = bytes((first.definition.opcode,))
        ret += site["to"].offset.to_bytes(3, "little")
    else:
        ret = _in_bank(site, first, "calls")

    return ret

def _operand(site:Site, platform:Platform, first:Found) -> bytes:
    """
    Name another address in an instruction that stays.

    Args:
        site: the site
        platform: the machine, which says which addresses are one place
        first: the instruction

    Returns:
        it, with its new operand

    Raises:
        ValueError: when its mode cannot reach the address
    """
    to:Address = site["to"]
    takes:Takes = first.definition.takes
    where:str = site["where"]
    ret:bytes = bytes((first.definition.opcode,))

    if (takes == Takes.LONG):
        ret += to.offset.to_bytes(3, "little")
    elif (takes == Takes.ABSOLUTE):
        bank:int|None = first.state.db

        if (bank is None):
            raise ValueError(
                f"{where}: {first.definition.mnemonic} reads through the " +
                "data bank, which is not known. Say db in state"
            )

        reached:int = (bank << 16) | (to.offset & 0xFFFF)

        # Work RAM, for one, shows in the low addresses of many banks.
        if (platform.address(reached, bank=to.bank) != to):
            raise ValueError(
                f"{where}: with the data bank {bank:#04x}, " +
                f"{first.definition.mnemonic} cannot reach {to}"
            )

        ret += (to.offset & 0xFFFF).to_bytes(2, "little")
    else:
        raise ValueError(
            f"{where}: an operand change is made to an absolute or long " +
            "address"
        )

    return ret

def _byte(site:Site, read:Read) -> Planned:
    """
    Plan a change to one data byte.

    Args:
        site: the site
        read: reads it as it now is

    Returns:
        the plan

    Raises:
        ValueError: when the byte there is not the one expected
    """
    span:AddressRange = AddressRange(
        site["address"],
        site["address"].offset + 1,
    )
    held:bytes|None = read(span)
    value:int|str|None = site["value"]

    if ((held is None) or (held[0] != site["byte"])):
        raise ValueError(
            f"{site['where']}: the byte at {site['address']} is not the " +
            "one expected"
        )

    if ((not isinstance(value, int)) or (value < 0) or (value > 0xFF)):
        raise ValueError(f"{site['where']}: a byte change sets one byte")

    ret:Planned = Planned(
        span=span,
        code=bytes((value,)),
        next=site["address"].plus(1),
        target=None,
    )

    return ret

def _setting(site:Site, settings:Mapping[str, int]) -> int:
    """
    Find a load's number.

    Args:
        site: the site
        settings: the values a build was given

    Returns:
        the number

    Raises:
        ValueError: when there is none, or the setting is not given
    """
    value:int|str|None = site["value"]
    ret:int = 0

    if (isinstance(value, int)):
        ret = value
    elif (isinstance(value, str)):
        if (value not in settings):
            raise ValueError(
                f"{site['where']}: names the setting {value!r}, which is " +
                "not given"
            )

        ret = settings[value]
    else:
        raise ValueError(f"{site['where']}: a load change needs a value")

    return ret

def _check_goes_to(site:Site, taken:list[Found]) -> None:
    """
    Refuse a site that does not say where its jump goes, or says wrong.

    Args:
        site: the site
        taken: what it covers

    Raises:
        ValueError: when it does
    """
    going:list[Found] = []

    for instruction in taken:
        if (instruction.goes_to is not None):
            going.append(instruction)

    where:str = site["where"]
    said:list[Address] = site["goes_to"]

    if ((len(going) == 0) and (said != [])):
        raise ValueError(f"{where}: says goes_to, and nothing there goes")

    if ((len(going) > 0) and (said == [])):
        raise ValueError(
            f"{where}: {going[0].definition.mnemonic} at " +
            f"{going[0].address} goes somewhere: say it in goes_to"
        )

    if (len(going) != len(said)):
        raise ValueError(
            f"{where}: it covers {len(going)} jumps, calls or branches, " +
            f"and goes_to says where {len(said)} go: say each, in order"
        )

    for found_one, goes in zip(going, said):
        if (found_one.goes_to != goes):
            raise ValueError(
                f"{where}: {found_one.definition.mnemonic} at " +
                f"{found_one.address} goes to {found_one.goes_to}, not " +
                f"{goes}"
            )

def _goes_to(
    instruction_set:Any,
    read:Read,
    here:Address,
    length:int,
) -> Address|None:
    """
    Find where an instruction says it goes.

    Args:
        instruction_set: the 65816
        read: reads code
        here: where it is
        length: how long it is

    Returns:
        its target, or None when it names none
    """
    ret:Address|None = None

    for source, target in instruction_set.direct_targets(
        [AddressRange(here, here.offset + length)],
        read,
    ):
        if (source == here):
            ret = target

    return ret

def _bytes_at(read:Read, here:Address, longest:int) -> bytes|None:
    """
    Read as much of an instruction's longest length as there is.

    Args:
        read: reads code
        here: where it starts
        longest: the most one takes

    Returns:
        the bytes, or None when not even one can be read
    """
    ret:bytes|None = None
    length:int = longest

    while ((ret is None) and (length > 0)):
        ret = read(AddressRange(here, here.offset + length))
        length -= 1

    return ret

def _listed(value:Any) -> list[Any]:
    """
    Take one or a list as a list.

    Args:
        value: what was written

    Returns:
        the list
    """
    ret:list[Any] = [value]

    if (isinstance(value, list)):
        ret = value

    return ret

def _place(
    value:Any,
    where:str,
    platform:Platform,
    symbols:Mapping[str, Address],
    bank:str|None,
) -> Address:
    """
    Read a place, as a number or a name.

    Args:
        value: what was written
        where: where it was written
        platform: the machine
        symbols: the names known
        bank: the bank (the image) a number is in, or None

    Returns:
        the place

    Raises:
        LookupError: when a name is not known
    """
    ret:Address|None = None

    if (isinstance(value, str)):
        name:str = names.as_source(value)

        if (name not in symbols):
            raise LookupError(
                f"{where}: {value!r} is not a name that is known"
            )

        ret = symbols[name]
    else:
        ret = platform.address(fields.number(value, where), bank=bank)

    return ret

def _facts(block:dict[Any, Any], where:str) -> dict[str, int]|None:
    """
    Read the state a site is decoded in.

    Args:
        block: the site
        where: where it was written

    Returns:
        the facts, or None
    """
    ret:dict[str, int]|None = None

    if ("state" in block):
        ret = {}

        for name, value in fields.mapping(block["state"], where).items():
            ret[fields.text(name, where)] = fields.number(value, where)

    return ret

def _value(block:dict[Any, Any], change:str, where:str) -> int|str|None:
    """
    Read a load's or a byte's value.

    Args:
        block: the site
        change: what it does
        where: where it was written

    Returns:
        a number, a setting's name, or None
    """
    ret:int|str|None = None

    if (change in ("load", "byte")):
        written:Any = fields.needed(block, "value", where)

        if (isinstance(written, str)):
            ret = written
        else:
            ret = fields.number(written, where)

    return ret

def _returns(block:dict[Any, Any], where:str) -> str|None:
    """
    Read how a return change returns.

    Args:
        block: the site
        where: where it was written

    Returns:
        rts, rtl, or None
    """
    ret:str|None = None

    if ("returns" in block):
        ret = fields.text(block["returns"], where)

        if (ret not in RETURNS):
            raise ValueError(f"{where}: returns is rts or rtl")

    return ret

def _label(block:dict[Any, Any], where:str) -> str|None:
    """
    Read the name a site's exits are named under.

    Args:
        block: the site
        where: where it was written

    Returns:
        it, in source, or None
    """
    ret:str|None = None

    if ("label" in block):
        ret = names.as_source(fields.text(block["label"], where))

    return ret
