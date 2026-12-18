"""
Lowering to MIPS I, the back end's compiling half.

A checked portable body goes in and a new tree at the machine level comes
out, for layout and encode. The MIPS I has 32 general registers, and
glorp.isa.mips_i.frame says which of them lowering uses for what.
"""

import math

from glorp.isa.mips_i import (
    emitter,
    frame,
    registry,
)
from glorp.isa.mips_i.asm.definition import Flow
from glorp.isa.mips_i.asm.instruction import Instruction
from glorp.isa.mips_i.expressions import Expressions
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
    LINE,
    blocks_of,
    statements_in,
)
from glorp.lexparse.printer import Printer
from glorp.portable import integers
from glorp.portable.checker import (
    Checked,
    Kind,
)


class Compiler:
    """
    Lowers one checked body, once.
    """

    def __init__(
        self,
        checked:Checked,
        registered:registry.Registry,
        isa:str,
    ) -> None:
        """
        Get ready to lower a body.

        Args:
            checked: the body
            registered: the instructions known
            isa: the isa of what comes out

        Raises:
            NotImplementedError: for another convention, or asm that
                                 lowering cannot be round
            ValueError: when the body is for another processor
        """
        self._checked:Checked = checked
        self._registry:registry.Registry = registered
        self._isa:str = isa
        self._printer:Printer = Printer()
        self._out:emitter.Emitter = emitter.Emitter(isa)

        if (checked.function.isa not in (None, isa)):
            raise ValueError(
                f"{checked.name} is {checked.function.isa}, not {isa}"
            )

        self._check_conventions()

        named:set[str] = set()
        written:set[str] = set()
        has_asm:bool = False
        asm_calls:bool = False

        # What asm touches is kept clear of.
        for node in statements_in(checked.function.body):
            if (isinstance(node, ASTInstruction)):
                instruction:Instruction = self._instruction(node)

                self._check_asm(node, instruction)
                has_asm = True
                named.update(instruction.registers_read())
                named.update(instruction.registers_written())
                written.update(instruction.registers_written())

                if (instruction.definition.flow == Flow.CALL):
                    asm_calls = True

        self._check_slots(checked.function.body)

        parameters:list[str] = []

        for name, _ in checked.parameters:
            parameters.append(name)

        self._frame:frame.Frame = frame.Frame(
            parameters,
            list(checked.locals),
            self._outgoing(asm_calls),
            named,
            written,
            has_asm,
            {
                name: (
                    integers.bits(element) // 8 * math.prod(dims)
                ) for name, (element, dims) in checked.arrays.items()
            },
        )
        self._expressions:Expressions = Expressions(
            checked,
            self._frame,
            self._out,
        )
        self._expressions.reserve(checked.labels())
        self._exit:str = self._expressions.new_label("return")
        self._exit_used:bool = False

    def lower(self) -> ASTFunctionDef:
        """
        Lower the body.

        Returns:
            a new function, all at the machine level

        Raises:
            NotImplementedError: when it needs what is not built
            ValueError: when something in it cannot be MIPS I
        """
        self._block(self._checked.function.body, is_last=True)

        # The frame's size is known only once the body is done.
        size:int = self._frame.size()
        opening:emitter.Emitter = emitter.Emitter(self._isa)
        closing:emitter.Emitter = emitter.Emitter(self._isa)

        self._open(opening, size)
        self._close(closing, size)

        nodes:list[ASTNode] = emitter.with_waits(
            opening.nodes + self._out.nodes + closing.nodes,
            self._registry,
            self._isa,
        )
        source:ASTFunctionDef = self._checked.function
        ret:ASTFunctionDef = ASTFunctionDef(
            source.name,
            namespace=source.namespace,
            isa=self._isa,
        )
        ret.doc = source.doc
        ret.annotations[emitter.LOWERED_FROM] = source

        for node in nodes:
            ret.add_node(node)

        return ret

    def _check_conventions(self) -> None:
        """
        Refuse a convention that is not built.

        Raises:
            NotImplementedError: when the body or what it calls has one
        """
        used:list[str|None] = [self._checked.convention]

        for callee in self._checked.calls.values():
            used.append(callee["convention"])

        for convention in used:
            if (convention not in (None, frame.CONVENTION)):
                raise NotImplementedError(
                    f"{self._checked.name} needs the convention " +
                    f"{convention!r}, and {self._isa} has only " +
                    f"{frame.CONVENTION} built"
                )

    def _outgoing(self, asm_calls:bool) -> int:
        """
        Say how much the body leaves on the stack for what it calls.

        Args:
            asm_calls: whether its asm calls anything

        Returns:
            the bytes, or 0 when it calls nothing
        """
        ret:int = 0
        home_area:int = len(frame.ARGUMENTS) * frame.SLOT_BYTES

        if (asm_calls):
            ret = home_area

        for callee in self._checked.calls.values():
            if (callee["kind"] == Kind.CALL):
                given:int = len(callee["parameters"]) * frame.SLOT_BYTES
                ret = max(ret, home_area, given)

        return ret

    def _instruction(self, node:ASTInstruction) -> Instruction:
        """
        Read a person's instruction as the processor has it.

        Args:
            node: the instruction

        Returns:
            it
        """
        definition, instruction_class = self._registry.named(node.mnemonic)
        ret:Instruction = instruction_class.lower(definition, node)

        return ret

    def _check_asm(
        self,
        node:ASTInstruction,
        instruction:Instruction,
    ) -> None:
        """
        Refuse asm that lowering cannot be round.

        Args:
            node: the instruction
            instruction: the same, as the processor has it

        Raises:
            NotImplementedError: when it is
        """
        why:str = ""
        flow:Flow = instruction.definition.flow
        written:set[str] = instruction.registers_written()

        if (flow in (Flow.BRANCH, Flow.JUMP)):
            why = "branches or jumps: use if, while or return"
        elif (frame.STACK in (instruction.registers_read() | written)):
            why = "uses sp, which lowering moves"
        elif ((frame.RETURN in written) and (flow != Flow.CALL)):
            why = "writes ra, which lowering returns by"
        else:
            # It is straight on, which is all that mixes.
            why = ""

        if (why != ""):
            raise NotImplementedError(
                f"{self._place(node)}asm.{node.spelled} among portable " +
                f"statements {why}. Or put it in a body that is all asm"
            )

    def _check_slots(self, body:list[ASTNode]) -> None:
        """
        Make sure that each call in asm has its slot written after it.

        Args:
            body: a block

        Raises:
            ValueError: when one has not, as lowering would fall into it
        """
        for number, node in enumerate(body):
            following:list[ASTNode] = body[(number + 1):(number + 2)]
            has_slot:bool = (
                (len(following) == 1) and
                (isinstance(following[0], ASTInstruction))
            )

            if (
                (isinstance(node, ASTInstruction)) and
                (not has_slot) and
                (self._instruction(node).definition.flow == Flow.CALL)
            ):
                raise ValueError(
                    f"{self._place(node)}write the delay slot of " +
                    f"asm.{node.spelled} straight after it"
                )

            for block in blocks_of(node):
                self._check_slots(block)

    def _place(self, node:ASTNode) -> str:
        """
        Say where a statement is, for an error.

        Args:
            node: the statement

        Returns:
            the body's name, and the line where that is known
        """
        ret:str = f"{self._checked.name}: "

        if (LINE in node.annotations):
            ret = f"{self._checked.name}, line {node.annotations[LINE]}: "

        return ret

    def _block(self, body:list[ASTNode], is_last:bool=False) -> None:
        """
        Lower a block.

        Args:
            body: its statements
            is_last: whether the function ends where it does
        """
        for number, node in enumerate(body):
            self._statement(
                node,
                ((is_last) and (number == len(body) - 1)),
            )

    def _statement(self, node:ASTNode, is_last:bool) -> None:
        """
        Lower one statement and the blocks it has.

        Args:
            node: the statement
            is_last: whether the function ends where it does

        Raises:
            TypeError: on what checking does not allow
        """
        if (isinstance(node, ASTInstruction)):
            self._out.take(node)
        else:
            self._out.begin(node, self._printer.print_first_line(node))

            match node:
                case ASTAssignment():
                    self._expressions.assign(node.target, node.value)
                case ASTFunctionCall():
                    self._expressions.call_statement(node)
                case ASTReturn():
                    self._return(node, is_last)
                case ASTIf():
                    self._if(node, is_last)
                case ASTWhile():
                    self._while(node)
                case ASTLabel():
                    self._out.label(node.name)
                case ASTGoto():
                    self._out.jump(node.target.name)
                case _:
                    raise TypeError(
                        f"{type(node).__name__} is not a statement"
                    )

    def _return(self, node:ASTReturn, is_last:bool) -> None:
        """
        Lower a return.

        Args:
            node: the return
            is_last: whether the function ends there anyway
        """
        if (node.value is not None):
            self._expressions.evaluate(node.value, frame.RESULT)

        if (not is_last):
            self._out.jump(self._exit)
            self._exit_used = True

    def _if(self, node:ASTIf, is_last:bool) -> None:
        """
        Lower an if.

        Args:
            node: the if
            is_last: whether the function ends where it does
        """
        otherwise:str = self._expressions.new_label("else")
        after:str = self._expressions.new_label("after")
        has_else:bool = (len(node.otherwise) > 0)
        goes_on:bool = True

        self._expressions.jump_if(node.condition, otherwise, False)

        # What is before an else is never where the function ends.
        self._block(node.body, ((is_last) and (not has_else)))

        if (len(node.body) > 0):
            goes_on = (not isinstance(node.body[-1], (ASTReturn, ASTGoto)))

        if ((has_else) and (goes_on)):
            self._out.begin(node, "past the else")
            self._out.jump(after)

        self._out.label(otherwise)
        self._block(node.otherwise, is_last)

        if ((has_else) and (goes_on)):
            self._out.label(after)

    def _while(self, node:ASTWhile) -> None:
        """
        Lower a while, with its test at the bottom.

        Args:
            node: the while
        """
        again:str = self._expressions.new_label("again")
        test:str = self._expressions.new_label("test")

        self._out.jump(test)
        self._out.label(again)
        self._block(node.body)
        self._out.begin(node, self._printer.print_first_line(node))
        self._out.label(test)
        self._expressions.jump_if(node.condition, again, True)

    def _open(self, out:emitter.Emitter, size:int) -> None:
        """
        Write what is before the body.

        Args:
            out: where to write
            size: the frame's
        """
        out.begin(self._checked.function, "what is kept, and the arguments")

        if (size > 0):
            out.op("addiu", frame.STACK, frame.STACK, -size)

        for register, offset in self._frame.saves():
            out.op("sw", register, emitter.place(offset, frame.STACK))

        for number, parameter in enumerate(self._checked.parameters):
            self._take_parameter(out, number, parameter, size)

    def _take_parameter(
        self,
        out:emitter.Emitter,
        number:int,
        parameter:tuple[str, str],
        size:int,
    ) -> None:
        """
        Put one argument in its home, extended as its type says.

        Args:
            out: where to write
            number: which, from 0
            parameter: its name and type
            size: the frame's
        """
        name, type_ = parameter
        home:frame.Home = self._frame.homes[name]
        into:str = frame.SCRATCH
        given:str = frame.SCRATCH

        if (isinstance(home, str)):
            into = home

        if (number < len(frame.ARGUMENTS)):
            given = frame.ARGUMENTS[number]
        else:
            # The caller's frame is straight above this one.
            given = into
            out.op(
                "lw",
                given,
                emitter.place(
                    size + (number * frame.SLOT_BYTES),
                    frame.STACK,
                ),
            )

        width:int = integers.bits(type_)

        # A caller is not trusted to have extended it.
        if (width < emitter.HALF_BITS * 2):
            if (integers.is_signed(type_)):
                shift:int = (emitter.HALF_BITS * 2) - width

                out.op("sll", into, given, shift)
                out.op("sra", into, into, shift)
            else:
                out.op("andi", into, given, (1 << width) - 1)
        elif (isinstance(home, str)):
            out.move(into, given)
        else:
            # A whole word can go straight to its slot.
            into = given

        if (isinstance(home, int)):
            out.op("sw", into, emitter.place(home, frame.STACK))

    def _close(self, out:emitter.Emitter, size:int) -> None:
        """
        Write what is after the body.

        Args:
            out: where to write
            size: the frame's
        """
        if (self._exit_used):
            out.label(self._exit)

        out.begin(self._checked.function, "back to the caller")

        for register, offset in self._frame.saves():
            out.op("lw", register, emitter.place(offset, frame.STACK))

        if (size > 0):
            out.op("addiu", frame.STACK, frame.STACK, size)

        out.op("jr", frame.RETURN)
        out.no_op()
