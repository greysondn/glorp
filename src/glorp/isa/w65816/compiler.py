"""
Lowering to the 65816, the back end's compiling half.

A checked portable body goes in and a new tree at the machine level comes
out, for layout and encode. It sets its own widths, so it runs whichever
way it is entered, and glorp.isa.w65816.frame says its convention.
"""

import math
from collections.abc import Mapping

from glorp.address import Address
from glorp.isa.w65816 import (
    emitter,
    frame,
    state as states,
    tidy,
)
from glorp.isa.w65816.expressions import Expressions
from glorp.isa.w65816.operations import Operations
from glorp.lexparse.ast import (
    ASTAssignment,
    ASTFunctionCall,
    ASTFunctionDef,
    ASTGoto,
    ASTIf,
    ASTInstruction,
    ASTLabel,
    ASTNode,
    ASTReturn,
    ASTWhile,
    statements_in,
)
from glorp.lexparse.printer import Printer
from glorp.portable import (
    integers,
    lowering,
)
from glorp.portable.checker import (
    Callee,
    Checked,
    Kind,
)

LOWERED_ENTRY:states.State = states.State(m=0, x=0)
"""
The state to call a lowered body in, as it takes any and these lose nothing.
"""


PUSHED_FRAME:int = 10
"""
The most bytes of frame that are made, and dropped, a word at a time by
pushes and pulls: each is a byte, and the stack pointer is moved in six.
"""


class Compiler:
    """
    Lowers one checked body, once.
    """

    def __init__(
        self,
        checked:Checked,
        isa:str,
        known:Mapping[Address, states.State|None],
        entered:states.State,
    ) -> None:
        """
        Get ready to lower a body.

        Args:
            checked: the body
            isa: the isa of what comes out
            known: the state on entry to what it may call, None for what
                   is lowered too and takes any
            entered: what is said of how this body is entered

        Raises:
            NotImplementedError: for asm, or a convention that is not built
            ValueError: when what is said does not fit what it needs
        """
        self._checked:Checked = checked
        self._isa:str = isa
        self._known:Mapping[Address, states.State|None] = known
        self._printer:Printer = Printer()

        if (checked.function.isa not in (None, isa)):
            raise ValueError(
                f"{checked.name} is {checked.function.isa}, not {isa}"
            )

        for node in statements_in(checked.function.body):
            if (isinstance(node, ASTInstruction)):
                raise NotImplementedError(
                    f"{self._checked.place(node)}asm among portable statements is " +
                    "not built on the 65816. Put it in a body that is all " +
                    "asm, and call that"
                )

        self._convention:str = self._convention_of(
            checked.convention,
            checked.name,
        )

        parameters:list[str] = []

        for _, type_ in checked.parameters:
            parameters.append(type_)

        self._check_registers(
            checked.name,
            parameters,
            checked.result,
            entered,
        )

        conventions:dict[ASTNode, str] = {}
        entries:dict[ASTNode, states.State] = {}

        for node, callee in checked.calls.items():
            if (callee["kind"] == Kind.CALL):
                if (callee["convention"] == frame.INTERRUPT):
                    raise ValueError(
                        f"{checked.name} calls {node.name}, which is " +
                        "entered by a vector and ends in rti: nothing " +
                        "calls it"
                    )

                conventions[node] = self._convention_of(
                    callee["convention"],
                    node.name,
                )
                entries[node] = self._entry_of(node, callee)

                self._check_registers(
                    node.name,
                    callee["parameters"],
                    callee["type"],
                    entries[node],
                )

        self._out:emitter.Emitter = emitter.Emitter(isa)
        self._frame:frame.Frame = frame.Frame(
            checked.locals,
            {
                name: (
                    integers.bits(element) // 8 * math.prod(dims)
                ) for name, (element, dims) in checked.arrays.items()
            },
        )
        self._result:frame.Value = ()

        if (checked.result is not None):
            self._result = self._frame.reserve(frame.words_in(checked.result))

        self._expressions:Expressions = Expressions(
            checked,
            self._frame,
            self._out,
            entries,
            conventions,
            entered.db,
            entered.dp,
        )
        self._expressions.operations.reserve(checked.labels())
        self._exit:str = self._expressions.operations.new_label("return")
        self._exit_used:bool = False

    def lower(self) -> ASTFunctionDef:
        """
        Lower the body.

        Returns:
            a new function, all at the machine level

        Raises:
            ValueError: when it is too big for its stack
        """
        source:ASTFunctionDef = self._checked.function
        nodes:list[ASTNode] = []
        closing:emitter.Emitter = emitter.Emitter(self._isa)
        ends_with:str = frame.RETURNS[self._convention]

        try:
            if (len(source.body) == 0):
                # It does nothing, so it has nothing to keep.
                closing.begin(source, "nothing, and back to the caller")
                closing.op(ends_with)
            else:
                self._block(source.body, is_last=True)

                # The frame's size is known only once the body is done.
                opening:emitter.Emitter = emitter.Emitter(self._isa)

                received:emitter.Emitter = emitter.Emitter(self._isa)
                answered:emitter.Emitter = emitter.Emitter(self._isa)

                self._receive(received)
                self._answer(answered)

                # What is left in X and Y at the end is read, so that
                # tidying keeps what puts it there.
                reads:list[ASTNode] = self._last_reads()
                body:list[ASTNode] = tidy.tidied(
                    received.nodes + self._out.nodes + answered.nodes +
                    reads,
                    self._private(),
                    self._kept(),
                )

                if (len(reads) > 0):
                    body = body[:len(body) - len(reads)]

                size:int = self._frame.size
                bare:list[ASTNode]|None = tidy.unframed(body, size)

                if (bare is not None):
                    body = bare
                    size = 0

                self._open(opening, size)
                self._close(closing, size)
                closing.op(ends_with)
                nodes = opening.nodes + body
        except ValueError as error:
            raise ValueError(f"{self._checked.name}: {error}") from error

        ret:ASTFunctionDef = ASTFunctionDef(
            source.name,
            namespace=source.namespace,
            isa=self._isa,
        )
        ret.doc = source.doc
        ret.annotations[emitter.LOWERED_FROM] = source

        for node in tidy.relaxed(nodes + closing.nodes):
            ret.add_node(node)

        return ret

    def _convention_of(self, said:str|None, whose:str) -> str:
        """
        Read a convention, which has to be said.

        Args:
            said: what data says
            whose: the function

        Returns:
            it

        Raises:
            NotImplementedError: for one that is not built
            ValueError: when none is said
        """
        if (said is None):
            raise ValueError(
                f"{self._checked.name} needs {whose}'s convention: " +
                f"{frame.NEAR} where it returns by rts, {frame.FAR} where " +
                "it returns by rtl. Which it is cannot be guessed"
            )

        if (said not in frame.RETURNS):
            raise NotImplementedError(
                f"{self._checked.name} needs the convention {said!r} for " +
                f"{whose}, and {self._isa} has only {frame.NEAR} and " +
                f"{frame.FAR} built"
            )

        ret:str = said

        return ret

    def _entry_of(self, node:ASTFunctionCall, callee:Callee) -> states.State:
        """
        Find the state a callee is to be called in.

        Args:
            node: the call
            callee: what it calls

        Returns:
            the state, with m and x known

        Raises:
            NotImplementedError: for a callee in emulation
            ValueError: when its widths are not known
        """
        address:Address = callee["address"]
        ret:states.State = LOWERED_ENTRY

        if (address in self._known):
            said:states.State|None = self._known[address]

            if (said is not None):
                ret = said
        else:
            ret = states.UNKNOWN

        if (ret.e == 1):
            raise NotImplementedError(
                f"{self._checked.place(node)}{node.name} is in emulation, and " +
                "calls into that are not built"
            )

        if ((ret.m is None) or (ret.x is None)):
            raise ValueError(
                f"{self._checked.place(node)}how wide {node.name} takes A, X and " +
                "Y is not known. Say it: {address: " +
                f"{address.offset:#x}, kind: entry_state, " +
                "state: {m: 0, x: 0}}, each 0 for a word or 1 for a byte"
            )

        return ret

    def _check_registers(
        self,
        whose:str,
        parameters:list[str],
        result:str|None,
        entered:states.State,
    ) -> None:
        """
        Refuse what A, X and Y cannot pass as they are entered.

        Args:
            whose: the function
            parameters: the types it takes
            result: the type it gives, or None
            entered: what is said of how it is entered

        Raises:
            NotImplementedError: for too many words, or for emulation
            ValueError: when a word would lose its top byte in X or Y
        """
        # How many bits each word that is passed has to keep.
        kept:list[int] = []

        for type_ in parameters:
            for _ in range(frame.words_in(type_)):
                kept.append(min(integers.bits(type_), frame.WORD_BITS))

        if (len(kept) > frame.ARGUMENT_WORDS):
            raise NotImplementedError(
                f"{whose} takes {len(kept)} words, and only the " +
                f"{frame.ARGUMENT_WORDS} that fit in A, X and Y are built"
            )

        if (entered.e == 1):
            raise NotImplementedError(
                f"{whose} is entered in emulation, where lowered code " +
                "cannot have words"
            )

        if (entered.x == 1):
            in_index:list[int] = kept[1:]

            if ((result is not None) and (frame.words_in(result) > 1)):
                in_index.append(frame.WORD_BITS)

            if (frame.WORD_BITS in in_index):
                raise ValueError(
                    f"{whose} is entered with x 1, so a word cannot be " +
                    "passed or given back in X or Y"
                )

    def _block(self, body:list[ASTNode], is_last:bool=False) -> bool:
        """
        Lower a block, as far as it can be reached.

        Args:
            body: its statements
            is_last: whether the function ends where it does

        Returns:
            whether it always returns
        """
        ret:bool = False
        pushed:int = self._out.pushed

        for number, node in enumerate(body):
            # What cannot be reached has no state to check widths by, but a
            # label can be gone to.
            if ((not ret) or (isinstance(node, ASTLabel))):
                ret = self._statement(
                    node,
                    ((is_last) and (number == len(body) - 1)),
                )

        if ((not ret) and (self._out.pushed != pushed)):
            raise ValueError(
                "A block pulls all that it pushes, and only that: a push " +
                "and its pull are in one block"
            )

        return ret

    def _statement(self, node:ASTNode, is_last:bool) -> bool:
        """
        Lower one statement and the blocks it has.

        Args:
            node: the statement
            is_last: whether the function ends where it does

        Returns:
            whether it always returns

        Raises:
            TypeError: on what checking does not allow
        """
        ret:bool = False

        self._out.begin(node, self._printer.print_first_line(node))

        match node:
            case ASTAssignment():
                self._expressions.assign(node.target, node.value)
            case ASTFunctionCall():
                self._expressions.call_statement(node)
            case ASTReturn():
                self._leave_clean("return")
                self._return(node, is_last)
                ret = True
            case ASTIf():
                ret = self._if(node, is_last)
            case ASTWhile():
                self._while(node)
            case ASTLabel():
                self._out.label(node.name)
            case ASTGoto():
                self._leave_clean("goto")
                self._out.jump(node.target.name)
                ret = True
            case _:
                raise TypeError(f"{type(node).__name__} is not a statement")

        return ret

    def _leave_clean(self, word:str) -> None:
        """
        Refuse to leave with something pushed that is not pulled.

        Args:
            word: what leaves

        Raises:
            ValueError: when something is
        """
        if (self._out.pushed != 0):
            raise ValueError(
                f"A {word} is after a push that is not pulled yet, which " +
                "would lose the stack: pull it first"
            )

    def _return(self, node:ASTReturn, is_last:bool) -> None:
        """
        Lower a return.

        Args:
            node: the return
            is_last: whether the function ends there anyway
        """
        if (node.value is not None):
            self._expressions.put(node.value, self._result)

        if (not is_last):
            self._out.jump(self._exit)
            self._exit_used = True

    def _if(self, node:ASTIf, is_last:bool) -> bool:
        """
        Lower an if.

        Args:
            node: the if
            is_last: whether the function ends where it does

        Returns:
            whether it returns both ways
        """
        otherwise:str = self._expressions.operations.new_label("else")
        after:str = self._expressions.operations.new_label("after")
        has_else:bool = (len(node.otherwise) > 0)

        self._expressions.jump_if(node.condition, otherwise, False)

        # What is before an else is never where the function ends.
        returned:bool = self._block(
            node.body,
            ((is_last) and (not has_else)),
        )
        needs_after:bool = ((has_else) and (not returned))

        if (needs_after):
            self._out.begin(node, "past the else")
            self._out.jump(after)

        self._out.label(otherwise)
        otherwise_returned:bool = self._block(node.otherwise, is_last)

        if (needs_after):
            self._out.label(after)

        ret:bool = ((returned) and (otherwise_returned))

        return ret

    def _while(self, node:ASTWhile) -> None:
        """
        Lower a while, with its test at the bottom.

        Args:
            node: the while
        """
        lowering.lower_while(
            self._expressions,
            self._out,
            self._block,
            self._printer.print_first_line(node),
            node,
        )

    def _saved(self) -> frame.Value:
        """
        Say where A, X and Y are saved, straight above the frame.

        Returns:
            their slots, in that order
        """
        first:int = self._frame.size + 1
        ret:frame.Value = (
            first,
            first + frame.WORD_BYTES,
            first + (2 * frame.WORD_BYTES),
        )

        return ret

    def _private(self) -> set[int]:
        """
        Say which of the frame only instructions that name it reach.

        Returns:
            the bytes, counted from 1: all but the arrays whose address is
            taken
        """
        ret:set[int] = set(range(1, self._frame.size + 1))

        for name in self._expressions.taken:
            element, dims = self._checked.arrays[name]
            start:int = self._frame.arrays[name]
            size:int = integers.bits(element) // 8 * math.prod(dims)

            ret -= set(range(start, start + size))

        return ret

    def _is_lean(self) -> bool:
        """
        Say whether the body keeps nothing of A, X and Y for the caller.

        A body that clobbers A, X and Y takes its arguments straight to
        their homes and gives its result in A and X. A frame that is made
        with the stack pointer moved through A, for a body that is given
        arguments, has to keep them first, so it saves A, X and Y as it
        pushes them.

        Returns:
            whether the registers are not kept
        """
        ret:bool = (
            self._checked.function.free_registers and
            not (
                (self._frame.size > PUSHED_FRAME) and
                (len(self._checked.parameters) > 0)
            )
        )

        return ret

    def _is_big(self) -> bool:
        """
        Say whether the frame is made and dropped with the stack pointer
        moved through A.

        Returns:
            whether it is
        """
        ret:bool = (self._frame.size > PUSHED_FRAME)

        return ret

    def _last_reads(self) -> list[ASTNode]:
        """
        Make what reads, at the end of a lean body, what it leaves in the
        registers, so that tidying does not take away what puts it there.

        Returns:
            instructions to take off again once it is tidied
        """
        ret:list[ASTNode] = []
        mnemonics:list[str] = []

        if (self._is_lean() and (len(self._result) > 0)):
            mnemonics.append("pha")

            if (len(self._result) > 1):
                mnemonics.append("phx")

            if (self._is_big()):
                mnemonics.append("phy")

        for mnemonic in mnemonics:
            ret.append(ASTInstruction(self._isa, mnemonic, []))

        return ret

    def _kept(self) -> set[int]:
        """
        Say which bytes above the frame hold the saved A, X and Y.

        Returns:
            them, counted as the frame's are, none where they are not saved
        """
        first:int = self._frame.size + 1
        ret:set[int] = set()

        if (not self._is_lean()):
            ret = set(range(first, first + (3 * frame.WORD_BYTES)))

        return ret

    def _open(self, out:emitter.Emitter, size:int) -> None:
        """
        Write what is before the body.

        Args:
            out: where to write
            size: the frame's bytes, which may be none
        """
        out.begin(self._checked.function, "what is kept, and the arguments")
        out.op("php")
        out.clear_flags(emitter.AT_HOME)

        if (not self._is_lean()):
            out.op("phy")
            out.op("phx")
            out.op("pha")

        if (0 < size <= PUSHED_FRAME):
            # A push is a byte for each word, where the stack pointer takes
            # six to move.
            for _ in range(size // frame.WORD_BYTES):
                out.op("pha")
        elif (size > 0):
            out.op("tsc")
            out.op("sec")
            out.immediate("sbc", size)
            out.op("tcs")

    def _receive(self, out:emitter.Emitter) -> None:
        """
        Write the arguments to their homes.

        Args:
            out: where to write
        """
        saved:frame.Value = self._saved()
        operations_out:Operations = Operations(out)
        is_lean:bool = self._is_lean()

        arrived:list[tuple[str, frame.Value]] = [
            (type_, slot)
            for name, type_ in self._checked.parameters
            for slot in self._frame.homes[name]
        ]
        sources:list[str] = frame.registers_of(
            self._checked.registers,
            [
                len(self._frame.homes[name])
                for name, _ in self._checked.parameters
            ],
            self._checked.name,
        )

        # What is in A is stored before A is used for another.
        for given in sorted(
            range(len(arrived)),
            key=lambda each: frame.USUAL_ORDER.index(sources[each]),
        ):
            type_, slot = arrived[given]
            register:str = sources[given]

            if (not is_lean):
                out.on_word("lda", saved[frame.USUAL_ORDER.index(register)])
            elif (register != "a"):
                out.op(f"t{register}a")

            # A caller is not trusted to have extended it.
            operations_out.extend(type_)
            out.on_word("sta", slot)

    def _answer(self, out:emitter.Emitter) -> None:
        """
        Write where the body is left, and its result to where it is given.

        Args:
            out: where to write
        """
        if (self._exit_used):
            out.label(self._exit)

        out.begin(self._checked.function, "the result, to where it is given")
        saved:frame.Value = self._saved()

        answer:str = self._checked.answer or "a"

        if (not self._is_lean()):
            # A result goes where A, and then X, is pulled from, or where
            # the register its entry names is.
            for place, word in enumerate(self._result):
                if (answer != "a"):
                    place = frame.USUAL_ORDER.index(answer)

                out.copy(saved[place], word)
        elif ((answer != "a") and (len(self._result) == 1)):
            out.on_word("lda", self._result[0])
            out.op(f"ta{answer}")
        else:
            # A result is left in A, and its high word in X. Where the
            # frame is dropped through A, it waits in Y.
            if (len(self._result) > 1):
                out.on_word("lda", self._result[1])
                out.op("tax")

            if (len(self._result) > 0):
                out.on_word("lda", self._result[0])

                if (self._is_big()):
                    out.op("tay")

    def _close(self, out:emitter.Emitter, size:int) -> None:
        """
        Write what is after the body, short of the return itself.

        Args:
            out: where to write
            size: the frame's bytes, which may be none
        """
        out.begin(self._checked.function, "back to the caller")
        is_lean:bool = self._is_lean()

        if (0 < size <= PUSHED_FRAME):
            # What is pulled is written over by the pulls after, or by Y.
            mnemonic:str = "pla"

            if (is_lean):
                mnemonic = "ply"

            for _ in range(size // frame.WORD_BYTES):
                out.op(mnemonic)
        elif (size > 0):
            out.op("tsc")
            out.op("clc")
            out.immediate("adc", size)
            out.op("tcs")

        if (is_lean and self._is_big() and (len(self._result) > 0)):
            out.op("tya")

        if (not is_lean):
            for mnemonic in ("pla", "plx", "ply"):
                out.op(mnemonic)

        out.op("plp")
