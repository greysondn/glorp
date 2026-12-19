"""
Translation: a machine-level function of one processor made into a new
tree of another's (or of the same one), by rules.

A translator is a set of rules for one (source, target) pair. A rule gets a
run of instructions with no label inside, and the facts about each, and
says how many of them it takes and what target nodes they become. Rules are
tried in order at each place, and a place no rule takes is an error. Each
node a rule makes records where what it was made from was, so that layout
gives back a source-to-target address map. See
docs/intermediate-language.md, "Translating between processors".
"""

import copy
from collections.abc import (
    Callable,
    Mapping,
    Sequence,
)
from typing import (
    Any,
    NamedTuple,
    Optional,
)

from glorp.address import Address
from glorp.contract import (
    Effects,
    InstructionSet,
    Reader,
)
from glorp.layout import (
    Placement,
    reaching_states,
)
from glorp.lexparse.ast import (
    ASTData,
    ASTFunctionDef,
    ASTInstruction,
    ASTLabel,
    ASTNode,
    ASTNumber,
    ASTOperand,
    ASTReference,
    ORIGIN,
    SOURCE_ADDRESS,
)

NO_EFFECTS:Effects = Effects(frozenset(), frozenset(), False, False, 0)
"""
What a statement that is not an instruction does.
"""


class Facts(NamedTuple):
    """
    What is known about one source instruction.

    Attributes:
        state: the source processor's state that reaches it
        effects: what it reads and writes there
        live_after: the registers and flags that may be read after it
                    before they are written, all of them where it leaves
                    the function
        cycles: the fewest and the most cycles it takes there
    """

    state:Any
    effects:Effects
    live_after:frozenset[str]
    cycles:tuple[int, int|None]


Rule = Callable[
    [Sequence[ASTInstruction], Sequence[Facts]],
    Optional[tuple[int, list[ASTNode]]],
]
"""
Answers, for a run of instructions from a place on and the facts about
each, how many of them it takes and what they become, or None to leave the
place to the next rule.
"""


class Run(NamedTuple):
    """
    What one rule did at one place.

    Attributes:
        source: where the first instruction it took was, or None
        taken: how many instructions it took
        made: how many target statements it made
        source_cycles: the fewest and most cycles of what it took
        target_cycles: the same of what it made, in the target's state
        source_length: how many bytes what it took was
        target_length: how many bytes what it made is
    """

    source:Address|None
    taken:int
    made:int
    source_cycles:tuple[int, int|None]
    target_cycles:tuple[int, int|None]
    source_length:int
    target_length:int


class Translated(NamedTuple):
    """
    A function, translated.

    Attributes:
        function: the new tree, of the target processor
        runs: what each rule did, in order
    """

    function:ASTFunctionDef
    runs:list[Run]


class Translator:
    """
    Translates functions from one processor to another by rules.
    """

    def __init__(
        self,
        source:Reader,
        target:InstructionSet,
        rules:Sequence[Rule],
        keep_length:bool=False,
    ) -> None:
        """
        Make a translator for one pair.

        Args:
            source: the processor translated from
            target: the processor translated to
            rules: the rules, tried in this order at each place
            keep_length: whether each run has to be as long as what it was
                         made from, so that nothing moves
        """
        self.source:Reader = source
        self.target:InstructionSet = target
        self.rules:list[Rule] = list(rules)
        self.keep_length:bool = keep_length

    def facts(
        self,
        function:ASTFunctionDef,
        entered:Optional[Mapping[str, Any]]=None,
    ) -> list[Facts]:
        """
        Work out the facts about each statement of a source function.

        Args:
            function: the function, all at the machine level
            entered: what is said of the state it is entered in, or None

        Returns:
            each statement's, in order; a statement that is not an
            instruction does nothing and takes no time
        """
        body:list[ASTNode] = _machine_body(function)
        states:list[Any] = reaching_states(
            body,
            self.source,
            self.source.initial_state(entered),
        )
        effects:list[Effects] = []
        timings:list[tuple[int, int|None]] = []

        for node, state in zip(body, states):
            if (isinstance(node, ASTInstruction)):
                effects.append(self.source.effects(node, state))
                timings.append(self.source.cycles(node, state))
            else:
                effects.append(NO_EFFECTS)
                timings.append((0, 0))

        live:list[frozenset[str]] = live_after(body, self.source, effects)
        ret:list[Facts] = []

        for index, state in enumerate(states):
            ret.append(Facts(
                state,
                effects[index],
                live[index],
                timings[index],
            ))

        return ret

    def translate(
        self,
        function:ASTFunctionDef,
        entered:Optional[Mapping[str, Any]]=None,
        target_entered:Optional[Mapping[str, Any]]=None,
    ) -> Translated:
        """
        Translate a function.

        Args:
            function: the function, all at the machine level
            entered: what is said of the source state it is entered in
            target_entered: the same of the target, or None to say the same
                            as of the source

        Returns:
            the new function and what each rule did

        Raises:
            ValueError: when a place has no rule, a rule takes what is not
                        there, or the function is not all machine level
        """
        body:list[ASTNode] = _machine_body(function)
        facts:list[Facts] = self.facts(function, entered)
        made:ASTFunctionDef = ASTFunctionDef(
            function.name,
            namespace=function.namespace,
            isa=self.target.name,
        )
        made.doc = function.doc
        made.annotated = function.annotated
        made.result_annotated = function.result_annotated
        made.annotations[ORIGIN] = (
            f"translated from {self.source.name} to {self.target.name}"
        )
        spans:list[tuple[Address|None, int, int, int, int]] = []
        index:int = 0

        while (index < len(body)):
            node:ASTNode = body[index]

            if (isinstance(node, ASTInstruction)):
                end:int = _run_end(body, index)
                taken, nodes = self._apply(body[index:end], facts[index:end])
                where:Address|None = node.annotations.get(SOURCE_ADDRESS)
                first:int = len(made.body)

                for new in nodes:
                    _note_origin(new, where)
                    made.add_node(new)

                if ((where is not None) and (len(nodes) > 0)):
                    made.body[first].annotations[ORIGIN] = f"from {where}"

                spans.append((where, index, taken, first, len(nodes)))
                index += taken
            else:
                kept:ASTNode = copy.deepcopy(node)
                made.add_node(kept)
                index += 1

        ret:Translated = Translated(
            made,
            self._runs(made, body, spans, facts, target_entered, entered),
        )

        return ret

    def _apply(
        self,
        run:Sequence[ASTNode],
        facts:Sequence[Facts],
    ) -> tuple[int, list[ASTNode]]:
        """
        Translate the start of a run by the first rule that takes it.

        Args:
            run: the instructions from here to the next label or data
            facts: the facts about each

        Returns:
            how many were taken, and what they became

        Raises:
            ValueError: when no rule takes it, or a rule takes too many
        """
        instructions:list[ASTInstruction] = []

        for node in run:
            if (isinstance(node, ASTInstruction)):
                instructions.append(node)

        found:tuple[int, list[ASTNode]]|None = None

        for rule in self.rules:
            if (found is None):
                found = rule(instructions, facts)

        if (found is None):
            where:Any = instructions[0].annotations.get(SOURCE_ADDRESS)
            raise ValueError(
                f"No rule translates {instructions[0].mnemonic} at " +
                f"{where} from {self.source.name} to {self.target.name}"
            )

        if ((found[0] < 1) or (found[0] > len(instructions))):
            raise ValueError(
                f"A rule took {found[0]} of a run of {len(instructions)}"
            )

        ret:tuple[int, list[ASTNode]] = found

        return ret

    def _runs(
        self,
        made:ASTFunctionDef,
        source_body:list[ASTNode],
        spans:list[tuple[Address|None, int, int, int, int]],
        facts:list[Facts],
        target_entered:Optional[Mapping[str, Any]],
        entered:Optional[Mapping[str, Any]],
    ) -> list[Run]:
        """
        Count each rule's cycles, before and after.

        Args:
            made: the new function
            source_body: the source's statements
            spans: each rule's source address, first source statement,
                   how many it took, its first new statement and how many
                   it made
            facts: the source's facts
            target_entered: what is said of the target's entry, or None
            entered: what is said of the source's, used when that is None

        Returns:
            each run

        Raises:
            ValueError: when a run is not as long as what it was made from,
                        and lengths are kept
        """
        said:Optional[Mapping[str, Any]] = target_entered

        if (said is None):
            said = entered

        body:list[ASTNode] = made.body
        states:list[Any] = reaching_states(
            body,
            self.target,
            self.target.initial_state(said),
        )
        made_cycles:list[tuple[int, int|None]] = []
        made_lengths:list[int] = []

        for node, state in zip(body, states):
            if (isinstance(node, ASTInstruction)):
                made_cycles.append(self.target.cycles(node, state))
                made_lengths.append(self.target.length(node, state))
            else:
                made_cycles.append((0, 0))
                made_lengths.append(0)

        ret:list[Run] = []

        for where, first, taken, position, count in spans:
            source_length:int = 0

            for index in range(first, first + taken):
                source_length += self.source.length(
                    source_body[index],
                    facts[index].state,
                )

            target_length:int = sum(made_lengths[position:position + count])

            if ((self.keep_length) and (source_length != target_length)):
                raise ValueError(
                    f"What is at {where} is {source_length} bytes and " +
                    f"becomes {target_length}, and nothing may move"
                )

            ret.append(Run(
                where,
                taken,
                count,
                _sum_cycles(facts[first:first + taken]),
                _added(made_cycles[position:position + count]),
                source_length,
                target_length,
            ))

        return ret


def live_after(
    body:Sequence[ASTNode],
    reader:Reader,
    effects:Sequence[Effects],
) -> list[frozenset[str]]:
    """
    Find what may be read after each statement before it is written.

    What leaves the function, by a return or a jump elsewhere, keeps all
    of it, and a call reads all of it, as neither is known here. All is
    every register and flag the function names.

    Args:
        body: the statements, all at the machine level
        reader: their processor
        effects: what each does

    Returns:
        each statement's
    """
    everything:set[str] = set()

    for each in effects:
        everything |= each.reads
        everything |= each.writes

    labeled:dict[str, int] = {}

    for number, node in enumerate(body):
        if (isinstance(node, ASTLabel)):
            labeled.setdefault(node.name, number)

    whole:frozenset[str] = frozenset(everything)
    live_in:list[frozenset[str]] = [frozenset()] * len(body)
    out:list[frozenset[str]] = [frozenset()] * len(body)
    is_changing:bool = True

    # Each pass only adds, and there are only so many names, so this ends.
    while (is_changing):
        is_changing = False

        for number in range(len(body) - 1, -1, -1):
            after:frozenset[str] = _live_out(
                body,
                reader,
                labeled,
                live_in,
                number,
                whole,
            )
            node:ASTNode = body[number]
            reads:frozenset[str] = effects[number].reads

            if ((isinstance(node, ASTInstruction)) and (reader.is_call(node))):
                reads = whole

            before:frozenset[str] = (after - effects[number].writes) | reads

            if ((before != live_in[number]) or (after != out[number])):
                live_in[number] = before
                out[number] = after
                is_changing = True

    ret:list[frozenset[str]] = out

    return ret


def address_map(placement:Placement) -> dict[Address, Address]:
    """
    Read where each translated place went, once laid out.

    Args:
        placement: the translated function, laid out

    Returns:
        each source address that something was made from, and the address
        of the first statement made from it
    """
    ret:dict[Address, Address] = {}

    for placed in placement.statements:
        where:Address|None = placed["node"].annotations.get(SOURCE_ADDRESS)

        if ((where is not None) and (where not in ret)):
            ret[where] = placed["address"]

    return ret


def identity(isa_name:str, target_name:Optional[str]=None) -> Rule:
    """
    Make the rule that keeps one instruction as it is: a translation to
    the same processor, or to one that runs the source's instructions as
    they are, as the 65816 in emulation mode runs the 6502's.

    Args:
        isa_name: the processor the instructions have to be
        target_name: the processor they become, or None for the same

    Returns:
        the rule
    """
    becomes:str = isa_name

    if (target_name is not None):
        becomes = target_name

    def rule(
        run:Sequence[ASTInstruction],
        facts:Sequence[Facts],
    ) -> tuple[int, list[ASTNode]]|None:
        """
        Keep the first instruction.

        Args:
            run: the instructions
            facts: the facts, which the identity does not need

        Returns:
            the first, copied, or None when it is another processor's
        """
        ret:tuple[int, list[ASTNode]]|None = None

        if (run[0].isa == isa_name):
            kept:ASTInstruction = copy.deepcopy(run[0])
            kept.isa = becomes
            ret = (1, [kept])

        return ret

    return rule


def site(
    places:Mapping[int, str],
    shim_of:Callable[[ASTInstruction, str], Optional[str]],
    call:ASTInstruction,
) -> Rule:
    """
    Make a site rule: an instruction that names a hardware place outright
    becomes a call to a shim, which does what the instruction did on the
    target's hardware. The call is copied from the one given, its operand
    the shim, so a call as long as the site keeps everything in place.

    Args:
        places: the source machine's hardware, each place by its name
        shim_of: answers, for an instruction and the place's name, the
                 shim's name in source, or None to leave it to later rules
        call: the call to write, as the target writes it, with one operand
              whose value is a reference that is replaced by the shim

    Returns:
        the rule
    """

    def rule(
        run:Sequence[ASTInstruction],
        facts:Sequence[Facts],
    ) -> tuple[int, list[ASTNode]]|None:
        """
        Make the first instruction a call, if it names a place.

        Args:
            run: the instructions
            facts: the facts, which the site does not need

        Returns:
            the call, or None
        """
        ret:tuple[int, list[ASTNode]]|None = None
        named:int|None = _named_number(run[0])
        shim:str|None = None

        if ((named is not None) and (named in places)):
            shim = shim_of(run[0], places[named])

        if (shim is not None):
            made:ASTInstruction = copy.deepcopy(call)
            made.operands[0].values[0] = ASTReference(shim)
            ret = (1, [made])

        return ret

    return rule


def _named_number(node:ASTInstruction) -> int|None:
    """
    Read the place an instruction names outright, as a number.

    Args:
        node: the instruction

    Returns:
        the number of its one operand, when that is a mode over a number,
        or None
    """
    ret:int|None = None

    if (
        (len(node.operands) == 1) and
        (isinstance(node.operands[0], ASTOperand)) and
        (len(node.operands[0].values) == 1) and
        (isinstance(node.operands[0].values[0], ASTNumber))
    ):
        ret = node.operands[0].values[0].value

    return ret


def _machine_body(function:ASTFunctionDef) -> list[ASTNode]:
    """
    Take a function's statements, refusing what is not machine level.

    Args:
        function: the function

    Returns:
        its statements

    Raises:
        ValueError: when one is not an instruction, a label or data
    """
    for node in function.body:
        if (not isinstance(node, (ASTInstruction, ASTLabel, ASTData))):
            raise ValueError(
                f"{function.name} is not all at the machine level, so it " +
                f"cannot be translated: it has a {type(node).__name__}"
            )

    ret:list[ASTNode] = list(function.body)

    return ret


def _run_end(body:Sequence[ASTNode], start:int) -> int:
    """
    Find where a run of instructions from a place ends.

    Args:
        body: the statements
        start: the first of the run

    Returns:
        the index after its last
    """
    ret:int = start

    while ((ret < len(body)) and (isinstance(body[ret], ASTInstruction))):
        ret += 1

    return ret


def _note_origin(node:ASTNode, where:Address|None) -> None:
    """
    Record what a new node was made from.

    Args:
        node: the node
        where: where that was, or None when it is not known
    """
    if (where is not None):
        node.annotations[SOURCE_ADDRESS] = where


def _live_out(
    body:Sequence[ASTNode],
    reader:Reader,
    labeled:Mapping[str, int],
    live_in:Sequence[frozenset[str]],
    number:int,
    whole:frozenset[str],
) -> frozenset[str]:
    """
    Work out what may be read after one statement.

    Args:
        body: the statements
        reader: their processor
        labeled: where each label is
        live_in: what may be read from each statement on, so far
        number: the statement
        whole: every name, for what leaves the function

    Returns:
        it
    """
    goes_on:bool = True
    labels:list[str] = []
    node:ASTNode = body[number]

    if (isinstance(node, ASTInstruction)):
        goes_on, labels = reader.following(node)

    found:set[str] = set()

    if (goes_on):
        if (number + 1 < len(body)):
            found |= live_in[number + 1]
        else:
            found |= whole

    for name in labels:
        if (name in labeled):
            found |= live_in[labeled[name]]
        else:
            found |= whole

    if ((isinstance(node, ASTInstruction)) and (reader.leaves(node))):
        found |= whole

    # Going nowhere in the function is going somewhere else.
    if ((not goes_on) and (len(labels) == 0)):
        found |= whole

    ret:frozenset[str] = frozenset(found)

    return ret


def _sum_cycles(facts:Sequence[Facts]) -> tuple[int, int|None]:
    """
    Add up the source cycles of some instructions.

    Args:
        facts: theirs

    Returns:
        the fewest and the most, None where one has no bound
    """
    timings:list[tuple[int, int|None]] = []

    for each in facts:
        timings.append(each.cycles)

    ret:tuple[int, int|None] = _added(timings)

    return ret


def _added(timings:Sequence[tuple[int, int|None]]) -> tuple[int, int|None]:
    """
    Add up ranges of cycles.

    Args:
        timings: each range

    Returns:
        their sum, the most None where one has no bound
    """
    fewest:int = 0
    most:int|None = 0

    for low, high in timings:
        fewest += low

        if ((most is None) or (high is None)):
            most = None
        else:
            most += high

    ret:tuple[int, int|None] = (fewest, most)

    return ret
