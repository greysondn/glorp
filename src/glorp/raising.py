"""
Raising a decoded function to portable code: the fragments a processor does
a sum or a copy of variables with, written as the statement they are. Load
a variable, clear the carry, add a number and store it is `x = x + 1`.

It is not a reading of the bytes back: the compiler makes the smallest form
of a statement, and the fragment is a hand's, so lowering what is raised does
not give the same bytes. It is the same meaning, and a function is raised
only when all of it is in the fragments, as assembly is not to be mixed into
a portable body.

The fragments are the same on each processor that works through an
accumulator, said in tokens, and each processor says what its instructions
are in them (`Vocabulary`):

- a load, the carry cleared or set (before or after it), the add or subtract
  that carries, and a store: `R = P + Q`, `R = P - Q`;
- a load, an operation that has no carry, and a store: `R = P & Q`, `|`, `^`,
  and a shift by one, `R = P << 1`;
- a load, one or more steps of the accumulator, and a store: `R = P + 3`;
- a step of memory: `P = P + 1`, `P = P - 1`;
- a load and a store: `R = P`, and of a number, `R = n`;
- what a processor says is no work, such as setting a width, which the
  compiler does for itself, and the return that ends the function.

- a compare of a variable and a branch on it, with the labels they go to,
  as the structure of a statement, where each label is gone to once and the
  jumps nest: `if (x < 5):` and its `else`, `while (x != 0):` and
  `do while (x < 5):`. The processor's compare and branch read what the
  condition is; it is the same for each processor that has the fragments.

Anything else, a call, a jump that is not one of those, a label that is
gone to otherwise, is not one, and the function is left as it is.
"""

from collections.abc import (
    Mapping,
    Sequence,
)
from typing import (
    Any,
    NamedTuple,
    Protocol,
)

from glorp.lexparse.ast import (
    ASTAssignment,
    ASTBinaryOperation,
    ASTBranch,
    ASTCompareBranch,
    ASTDoWhile,
    ASTGoto,
    ASTIf,
    ASTLabel,
    ASTLoop,
    ASTNode,
    ASTFunctionCall,
    ASTNumber,
    ASTReference,
    ASTSubscript,
    ASTWhile,
    Operator,
    PULL_WORD,
    PUSH_WORD,
)

LOAD:str = "load"
"""
Reads a variable or a number into the accumulator.
"""

STORE:str = "store"
"""
Writes the accumulator to a variable.
"""

OPERATION:str = "operation"
"""
Works the accumulator with something, where nothing else has to be done
first: an operation with no carry, or one that the decoder has joined to the
carry it needed.
"""

CLEAR:str = "clear"
"""
Clears the carry.
"""

SET:str = "set"
"""
Sets the carry.
"""

ADD_CARRY:str = "add with carry"
"""
Adds with the carry in.
"""

SUBTRACT_CARRY:str = "subtract with carry"
"""
Subtracts with the carry in.
"""

STEP:str = "step"
"""
Adds one to or takes one from the accumulator.
"""

STEP_MEMORY:str = "step memory"
"""
Adds one to or takes one from memory.
"""

PUSH:str = "push"
"""
Puts the accumulator on the stack.
"""

PULL:str = "pull"
"""
Takes the top of the stack into the accumulator.
"""

LONGEST:int = 8
"""
The most statements a fragment is: a load, up to six steps and a store.
"""


class Token(NamedTuple):
    """
    What one statement is, as far as the fragments go.

    Attributes:
        kind: which of the kinds above
        operator: what a step, operation or carrying instruction does
        written: the operand of a load, store, operation or step of memory
    """

    kind:str
    operator:Operator|None=None
    written:ASTNode|None=None


class Vocabulary(Protocol):
    """
    What one processor says its instructions are.
    """

    def bits(self) -> int|None:
        """
        Say how many bits the accumulator is, where it is.

        Returns:
            the bits, or None where they are not known
        """
        ...

    def token(self, node:ASTNode) -> Token|None:
        """
        Say what a statement is.

        Args:
            node: the statement

        Returns:
            its token, or None where it is none of them
        """
        ...

    def is_no_work(self, node:ASTNode, is_last:bool) -> bool:
        """
        Say whether a statement is no work: a width that is set, which what
        is raised will set for itself, or the return that ends the function.
        It may note what it says, such as the width, for what follows.

        Args:
            node: the statement
            is_last: whether it is the last of the function

        Returns:
            True when it is
        """
        ...

    def variable(self, written:ASTNode) -> ASTNode|None:
        """
        Read an operand as a variable of the right width.

        Args:
            written: the operand

        Returns:
            a reference to it, or None where it is not one, or is the wrong
            width or one that is not known
        """
        ...

    def value(self, written:ASTNode) -> ASTNode|None:
        """
        Read an operand as something that is worked with: a variable of the
        right width, or a number.

        Args:
            written: the operand

        Returns:
            the reference or number, or None
        """
        ...


COMPARES:dict[str, Operator] = {
    "==": Operator.EQUAL,
    "!=": Operator.NOT_EQUAL,
    "<": Operator.LESS,
    ">=": Operator.GREATER_EQUAL,
    ">": Operator.GREATER,
    "<=": Operator.LESS_EQUAL,
}
"""
How a compare and branch reads, as the operator it is.
"""

REVERSED:dict[Operator, Operator] = {
    Operator.EQUAL: Operator.NOT_EQUAL,
    Operator.NOT_EQUAL: Operator.EQUAL,
    Operator.LESS: Operator.GREATER_EQUAL,
    Operator.GREATER_EQUAL: Operator.LESS,
    Operator.GREATER: Operator.LESS_EQUAL,
    Operator.LESS_EQUAL: Operator.GREATER,
}
"""
The comparison that holds exactly when another does not: a branch is taken
when its condition holds, and the statement it skips is done when it does not.
"""

ZERO_CONDITIONS:dict[str, Operator] = {
    "flags.zero": Operator.EQUAL,
    "not flags.zero": Operator.NOT_EQUAL,
}
"""
The branches that read a load as a variable that is, or is not, zero.
"""

Raised = tuple[ASTNode|None, int]
"""
A statement, or None for what is no work, and how many statements it was.
"""

CARRYING:tuple[tuple[tuple[str, ...], Operator], ...] = (
    ((CLEAR, LOAD, ADD_CARRY, STORE), Operator.ADD),
    ((LOAD, CLEAR, ADD_CARRY, STORE), Operator.ADD),
    ((SET, LOAD, SUBTRACT_CARRY, STORE), Operator.SUBTRACT),
    ((LOAD, SET, SUBTRACT_CARRY, STORE), Operator.SUBTRACT),
)
"""
The shapes of a sum that carries, in each order it is written, and what it
does. The add needs the carry clear and the subtract needs it set.
"""


class Raiser:
    """
    Raises one function, once.
    """

    def __init__(self, vocabulary:Vocabulary) -> None:
        """
        Get ready.

        Args:
            vocabulary: what the processor's instructions are
        """
        self._words:Vocabulary = vocabulary

    def raised(self, body:Sequence[ASTNode]) -> list[ASTNode]|None:
        """
        Raise a body.

        Args:
            body: the statements

        Returns:
            the statements they are, or None where any is not in a fragment
            or a structure
        """
        ret:list[ASTNode]|None = None

        # A loop of the machine level is one block with its own test: it is
        # not read here.
        if (not any(isinstance(node, ASTLoop) for node in body)):
            self._body:list[ASTNode] = list(body)
            self._jumps:dict[str, list[int]] = {}
            self._labels:dict[str, int] = {}

            for number, node in enumerate(self._body):
                if (isinstance(node, ASTLabel)):
                    self._labels[node.name] = number
                elif (isinstance(node, (ASTGoto, ASTBranch, ASTCompareBranch))):
                    self._jumps.setdefault(node.target.name, []).append(number)

            ret = self._block(0, len(self._body))

        return ret

    def _block(self, start:int, end:int) -> list[ASTNode]|None:
        """
        Raise the statements from one place up to another.

        Args:
            start: the first
            end: one past the last

        Returns:
            the statements they are, or None where any is not raised
        """
        ret:list[ASTNode]|None = []
        number:int = start

        while ((ret is not None) and (number < end)):
            found:Raised|None = self._statement(number, end)

            if (found is None):
                ret = None
            else:
                if (found[0] is not None):
                    ret.append(found[0])

                number += found[1]

        if ((ret is not None) and (not _is_balanced(ret))):
            ret = None

        return ret

    def _statement(self, number:int, end:int) -> Raised|None:
        """
        Read what is at a place: a structure, or a fragment.

        Args:
            number: where
            end: one past the last statement of the block it is in

        Returns:
            what it is and how many statements, or None where it is neither
        """
        ret:Raised|None = None
        node:ASTNode = self._body[number]

        if (self._words.is_no_work(node, number == len(self._body) - 1)):
            ret = (None, 1)
        elif (isinstance(node, ASTLabel)):
            ret = self._labelled(number, end)
        elif (self._is_test(number, end)):
            ret = self._if(number, end)
        else:
            ret = self._fragment(number, end)

        return ret

    def _is_test(self, number:int, end:int) -> bool:
        """
        Say whether a load and a branch on it are at a place.

        Args:
            number: where
            end: one past the last statement of the block

        Returns:
            True when a conditional jump follows the statement
        """
        ret:bool = (
            (number + 1 < end) and
            (isinstance(self._body[number + 1], (
                ASTBranch,
                ASTCompareBranch,
            )))
        )

        return ret

    def _condition(self, number:int) -> ASTNode|None:
        """
        Read a load and the jump after it as the condition it jumps on.

        Args:
            number: where the load is

        Returns:
            the comparison that holds when the jump is taken, or None where
            it is no comparison of a variable
        """
        ret:ASTNode|None = None
        token:Token|None = self._words.token(self._body[number])
        jump:ASTNode = self._body[number + 1]
        variable:ASTNode|None = None

        if ((token is not None) and (token.kind == LOAD)):
            variable = self._words.variable(token.written)

        if (variable is None):
            pass
        elif (isinstance(jump, ASTCompareBranch)):
            value:ASTNode|None = self._words.value(jump.operand)

            if ((jump.register == "a") and (value is not None)):
                ret = ASTBinaryOperation(
                    COMPARES[jump.operator],
                    variable,
                    value,
                )
        elif (jump.condition in ZERO_CONDITIONS):
            ret = ASTBinaryOperation(
                ZERO_CONDITIONS[jump.condition],
                variable,
                ASTNumber(0),
            )

        return ret

    def _labelled(self, number:int, end:int) -> Raised|None:
        """
        Read a label: the top of a loop, where one jump goes back to it, or
        the place structures end, where only jumps from before it go.

        Args:
            number: where the label is
            end: one past the last statement of the block

        Returns:
            the loop and how many statements it is, or None where it is not
            one; a label gone to from before only is no work
        """
        ret:Raised|None = None
        jumps:list[int] = self._jumps.get(self._body[number].name, [])

        later:list[int] = [jump for jump in jumps if (jump > number)]

        # What jumps to it is all before it: the structures that did have
        # read it, and it is only where they end.
        if (len(later) == 0):
            ret = (None, 1)
        elif (len(later) == 1):
            if (isinstance(self._body[later[0]], ASTGoto)):
                ret = self._while(number, later[0], end)
            else:
                ret = self._do_while(number, later[0], end)

        return ret

    def _only_inside(self, label:str, start:int, end:int) -> bool:
        """
        Say whether a structure's jump to a label is one of those to it,
        and all of them are from before it: the others are from structures
        that hold this one, which end at the same label.

        Args:
            label: the label's name
            start: where the structure's jump is
            end: where the label is

        Returns:
            True when it is, and no jump to the label is from after it
        """
        jumps:list[int] = self._jumps.get(label, [])
        ret:bool = (
            (start in jumps) and
            (all((jump < end) for jump in jumps))
        )

        return ret

    def _state(self) -> object:
        """
        Say what the processor has noted that a block could change.

        Returns:
            it, to compare with what it is after
        """
        taker:Any = getattr(self._words, "width_state", None)
        ret:object = taker() if (taker is not None) else None

        return ret

    def _inner(self, start:int, end:int) -> list[ASTNode]|None:
        """
        Raise a block that is in a structure, which has to leave the
        processor as it found it, as it may or may not be done.

        Args:
            start: the first statement
            end: one past the last

        Returns:
            the statements, or None where any is not raised, or the block
            is empty, or it changes what the processor has noted
        """
        before:object = self._state()
        ret:list[ASTNode]|None = self._block(start, end)

        if ((ret is not None) and ((len(ret) == 0) or (
            self._state() != before
        ))):
            ret = None

        return ret

    def _if(self, number:int, end:int) -> Raised|None:
        """
        Read a load and a branch forward over what is done when it does not
        jump, and its else where the block ends in a jump over another.

        Args:
            number: where the load is
            end: one past the last statement of the block

        Returns:
            the if and how many statements, or None
        """
        ret:Raised|None = None
        condition:ASTNode|None = self._condition(number)
        jump:ASTNode = self._body[number + 1]
        skipped:int|None = self._labels.get(jump.target.name)

        if ((condition is not None) and (skipped is not None) and (
            (number + 2 < skipped <= end) and
            (self._only_inside(jump.target.name, number + 1, skipped))
        )):
            ret = self._made_if(number, condition, skipped, end)

        return ret

    def _made_if(
        self,
        number:int,
        condition:ASTNode,
        skipped:int,
        end:int,
    ) -> Raised|None:
        """
        Make an if of the statements between a branch and its label.

        Args:
            number: where the load is
            condition: when the branch is taken
            skipped: where the label it goes to is
            end: one past the last statement of the block

        Returns:
            the if and how many statements, or None
        """
        ret:Raised|None = None
        last:ASTNode = self._body[skipped - 1]
        other:int|None = None
        then_end:int = skipped
        otherwise:list[ASTNode]|None = []

        if (isinstance(last, ASTGoto)):
            other = self._labels.get(last.target.name)

            # A jump over the else, past the label of it.
            if ((other is not None) and (skipped < other <= end) and (
                self._only_inside(last.target.name, skipped - 1, other)
            )):
                then_end = skipped - 1
            else:
                other = None

        taken:list[ASTNode]|None = self._inner(number + 2, then_end)

        if (other is not None):
            otherwise = self._inner(skipped + 1, other)

        if ((taken is not None) and (otherwise is not None)):
            made:ASTIf = ASTIf(_reversed(condition))

            for statement in taken:
                made.add_node(statement)

            for statement in otherwise:
                made.add_otherwise(statement)

            count:int = (other if (other is not None) else skipped)
            ret = (made, _through(count, end) - number)

        return ret

    def _while(self, number:int, back:int, end:int) -> Raised|None:
        """
        Read a label, a load and a branch out, a block, and the jump back.

        Args:
            number: where the label is
            back: where the jump back to it is
            end: one past the last statement of the block it is in

        Returns:
            the while and how many statements, or None
        """
        ret:Raised|None = None
        condition:ASTNode|None = None
        out:int|None = None

        if (self._is_test(number + 1, end)):
            condition = self._condition(number + 1)
            out = self._labels.get(self._body[number + 2].target.name)

        if ((condition is not None) and (out == back + 1) and (
            (out <= end) and
            (self._only_inside(
                self._body[number + 2].target.name, number + 2, out,
            ))
        )):
            inner:list[ASTNode]|None = self._inner(number + 3, back)

            if (inner is not None):
                made:ASTWhile = ASTWhile(_reversed(condition))

                for statement in inner:
                    made.add_node(statement)

                ret = (made, _through(out, end) - number)

        return ret

    def _do_while(self, number:int, test:int, end:int) -> Raised|None:
        """
        Read a label, a block, and a load and a branch back to the label.

        Args:
            number: where the label is
            test: where the branch back is
            end: one past the last statement of the block it is in

        Returns:
            the do while and how many statements, or None
        """
        ret:Raised|None = None
        inner:list[ASTNode]|None = None

        if ((test < end) and (test - 1 > number + 1)):
            inner = self._inner(number + 1, test - 1)

        condition:ASTNode|None = None

        if (inner is not None):
            condition = self._condition(test - 1)

        if ((inner is not None) and (condition is not None)):
            made:ASTDoWhile = ASTDoWhile(condition)

            for statement in inner:
                made.add_node(statement)

            ret = (made, test + 1 - number)

        return ret

    def _fragment(self, number:int, end:int) -> Raised|None:
        """
        Read what is at a place as a fragment.

        Args:
            number: where
            end: one past the last statement of the block it is in

        Returns:
            what it is and how many statements, or None where it is no
            fragment
        """
        ret:Raised|None = None
        tokens:list[Token] = []

        for each in self._body[number:min(end, number + LONGEST)]:
            token:Token|None = self._words.token(each)

            if (token is None):
                break

            tokens.append(token)

        for matcher in (
            self._summed,
            self._stepped,
            self._in_memory,
            self._copied,
            self._pushed,
            self._pulled,
        ):
            if (ret is None):
                ret = matcher(tokens)

        return ret

    def _summed(self, tokens:list[Token]) -> Raised|None:
        """
        Read a load, an operation and a store, or a sum that carries.

        Args:
            tokens: the next statements

        Returns:
            the statement, or None
        """
        ret:Raised|None = None
        kinds:tuple[str, ...] = tuple(token.kind for token in tokens)

        if (kinds[:3] == (LOAD, OPERATION, STORE)):
            ret = self._sum(
                tokens[0],
                tokens[1].operator,
                tokens[1].written,
                tokens[2],
                3,
            )

        for shape, operator in CARRYING:
            if (ret is None and kinds[:len(shape)] == shape):
                held:list[Token] = tokens[:len(shape)]
                ret = self._sum(
                    held[shape.index(LOAD)],
                    operator,
                    held[shape.index(ADD_CARRY if (
                        operator == Operator.ADD
                    ) else SUBTRACT_CARRY)].written,
                    held[shape.index(STORE)],
                    len(shape),
                )

        return ret

    def _sum(
        self,
        load:Token,
        operator:Operator|None,
        written:ASTNode|None,
        store:Token,
        used:int,
    ) -> Raised|None:
        """
        Write `into = left operator right` where each is a variable or a
        number the processor can hold.

        Args:
            load: what is loaded
            operator: what is done
            written: the operand of the operation
            store: what is stored
            used: how many statements it was

        Returns:
            the statement, or None
        """
        ret:Raised|None = None
        left:ASTNode|None = self._words.variable(load.written)
        right:ASTNode|None = self._words.value(written)
        into:ASTNode|None = self._words.variable(store.written)

        if ((None not in (left, right, into)) and (operator is not None)):
            ret = (
                ASTAssignment(
                    into,
                    ASTBinaryOperation(operator, left, right),
                ),
                used,
            )

        return ret

    def _stepped(self, tokens:list[Token]) -> Raised|None:
        """
        Read a load, steps of the accumulator, and a store.

        Args:
            tokens: the next statements

        Returns:
            the statement, or None
        """
        ret:Raised|None = None
        count:int = 1

        if ((len(tokens) > 2) and (tokens[0].kind == LOAD)):
            while (
                (count < len(tokens)) and
                (tokens[count].kind == STEP) and
                (tokens[count].operator == tokens[1].operator)
            ):
                count += 1

            if ((count > 1) and (count < len(tokens)) and
                    (tokens[count].kind == STORE)):
                ret = self._stepped_to(tokens, count)

        return ret

    def _stepped_to(self, tokens:list[Token], count:int) -> Raised|None:
        """
        Write the sum a run of steps is.

        Args:
            tokens: the statements, a load, the steps and a store
            count: where the store is

        Returns:
            the statement, or None
        """
        ret:Raised|None = None
        left:ASTNode|None = self._words.variable(tokens[0].written)
        into:ASTNode|None = self._words.variable(tokens[count].written)

        if ((left is not None) and (into is not None)):
            ret = (
                ASTAssignment(into, ASTBinaryOperation(
                    tokens[1].operator,
                    left,
                    ASTNumber(count - 1),
                )),
                count + 1,
            )

        return ret

    def _in_memory(self, tokens:list[Token]) -> Raised|None:
        """
        Read a step of memory.

        Args:
            tokens: the next statements

        Returns:
            the statement, or None
        """
        ret:Raised|None = None

        if ((len(tokens) > 0) and (tokens[0].kind == STEP_MEMORY)):
            place:ASTNode|None = self._words.variable(tokens[0].written)

            if (place is not None):
                ret = (
                    ASTAssignment(place, ASTBinaryOperation(
                        tokens[0].operator,
                        _again(place),
                        ASTNumber(1),
                    )),
                    1,
                )

        return ret

    def _copied(self, tokens:list[Token]) -> Raised|None:
        """
        Read a load and a store of a variable or a number.

        Args:
            tokens: the next statements

        Returns:
            the statement, or None
        """
        ret:Raised|None = None

        if (
            (len(tokens) > 1) and
            ([tokens[0].kind, tokens[1].kind] == [LOAD, STORE])
        ):
            value:ASTNode|None = self._words.value(tokens[0].written)
            into:ASTNode|None = self._words.variable(tokens[1].written)

            if ((value is not None) and (into is not None)):
                ret = (ASTAssignment(into, value), 2)

        return ret


    def _pushed(self, tokens:list[Token]) -> Raised|None:
        """
        Read a load of a variable or a number, and a push of it.

        Args:
            tokens: the next statements

        Returns:
            the statement, or None
        """
        ret:Raised|None = None
        bits:int|None = self._words.bits()

        if (
            (bits is not None) and
            (len(tokens) > 1) and
            ([tokens[0].kind, tokens[1].kind] == [LOAD, PUSH])
        ):
            value:ASTNode|None = self._words.value(tokens[0].written)

            if (value is not None):
                ret = (_stack_call(PUSH_WORD, bits, [value]), 2)

        return ret

    def _pulled(self, tokens:list[Token]) -> Raised|None:
        """
        Read a pull, and a store of it, or a pull alone that drops the top.

        Args:
            tokens: the next statements

        Returns:
            the statement, or None
        """
        ret:Raised|None = None
        bits:int|None = self._words.bits()

        if (
            (bits is not None) and
            (len(tokens) > 0) and
            (tokens[0].kind == PULL)
        ):
            into:ASTNode|None = None

            if ((len(tokens) > 1) and (tokens[1].kind == STORE)):
                into = self._words.variable(tokens[1].written)

            if (into is None):
                ret = (_stack_call(PULL_WORD, bits, []), 1)
            else:
                ret = (
                    ASTAssignment(into, _stack_call(PULL_WORD, bits, [])),
                    2,
                )

        return ret


def _stack_call(word:str, bits:int, given:list[ASTNode]) -> ASTFunctionCall:
    """
    Write a push or a pull of an unsigned integer as wide as the accumulator.

    Args:
        word: the call
        bits: the width
        given: what it is given besides the type

    Returns:
        the call
    """
    ret:ASTFunctionCall = ASTFunctionCall(
        ASTReference(word),
        given,
        f"UInt{bits}",
    )

    return ret


def _is_balanced(statements:list[ASTNode]) -> bool:
    """
    Say whether a block pulls all it pushes, and never pulls before it
    pushes. What is inside a statement of it is a block of its own.

    Args:
        statements: the block

    Returns:
        whether it does
    """
    held:int = 0
    ret:bool = True

    for each in statements:
        call:ASTNode = each

        if (isinstance(each, ASTAssignment)):
            call = each.value

        if (isinstance(call, ASTFunctionCall)):
            if (call.name == PUSH_WORD):
                held += 1
            elif (call.name == PULL_WORD):
                held -= 1
                ret = ((ret) and (held >= 0))

    ret = ((ret) and (held == 0))

    return ret


def variable_of(
    reference:ASTReference,
    bits:int|None,
    widths:Mapping[str, int],
    arrays:Mapping[str, tuple[int, int]]|None,
) -> ASTNode|None:
    """
    Read a name and the bytes after it as a variable of a width: the
    variable itself, or an element of an array of that width, where the
    bytes after it are a whole number of elements inside it.

    Args:
        reference: the operand's name, with the bytes after it
        bits: the width wanted
        widths: the bits of each variable, by name
        arrays: for each array, the bits of an element and how many there
                are, by name

    Returns:
        the reference, or `name[index]`, or None where it is neither
    """
    ret:ASTNode|None = None
    shape:tuple[int, int]|None = (arrays or {}).get(reference.name)
    size:int = (bits or 0) // 8

    if (bits is None):
        pass
    elif (shape is None):
        if ((reference.addend == 0) and (
            widths.get(reference.name) == bits
        )):
            ret = ASTReference(reference.name)
    elif ((shape[0] == bits) and (reference.addend % size == 0)):
        index:int = reference.addend // size

        if (0 <= index < shape[1]):
            ret = ASTSubscript(
                ASTReference(reference.name),
                ASTNumber(index),
            )

    return ret


def _through(label:int, end:int) -> int:
    """
    Say where what is read ends, past the label it goes to where that label
    is this block's own, and at the label where it is the end of the block
    that holds this one: its structures end there too.

    Args:
        label: where the label is
        end: one past the last statement of the block

    Returns:
        where to read on from
    """
    return label + 1 if (label < end) else label


def _reversed(condition:ASTNode) -> ASTNode:
    """
    Give the condition that holds when a comparison does not.

    Args:
        condition: a comparison

    Returns:
        the comparison that is its reverse
    """
    ret:ASTNode = ASTBinaryOperation(
        REVERSED[condition.operator],
        condition.left,
        condition.right,
    )

    return ret


def _again(place:ASTNode) -> ASTNode:
    """
    Write a variable that is named a second time.

    Args:
        place: a reference

    Returns:
        another of the same
    """
    ret:ASTNode = type(place)(place.name)

    return ret
