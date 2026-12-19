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
- a load, one or more steps of the accumulator, and a store: `R = P + 3`, and
  as many steps as there are, worked from the left: `R = P + Q - 3 & 0xf0`;
- a step of memory: `P = P + 1`, `P = P - 1`;
- a load and a store: `R = P`, and of a number, `R = n`;
- what a processor says is no work, such as setting a width, which the
  compiler does for itself, and the return that ends the function.

- a compare of a variable and a branch on it, with the labels they go to,
  as the structure of a statement, where each label is gone to once and the
  jumps nest: `if (x < 5):` and its `else`, `while (x != 0):` and
  `do while (x < 5):`. The processor's compare and branch read what the
  condition is; it is the same for each processor that has the fragments.
  A condition may be several tests, each a compare and a jump (a compare of
  what is still in the accumulator needs no load): a jump over the block
  is an `and`, and a jump to the start of the block is an `or`, so
  `if ((x >= 3) and (y < 9)):`. An `if` and a `while` read them; a
  `do while` has one test.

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

LONGEST:int = 32
"""
The most statements a fragment is: a load, many steps and a store.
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

Raised = tuple[ASTNode|list[ASTNode]|None, int]
"""
A statement, or several, or None for what is no work, and how many statements
it was.
"""


class Test(NamedTuple):
    """
    One test of a condition: a compare of a variable and the jump on it.

    Attributes:
        condition: the comparison that holds when the jump is taken
        jump: the jump
        stop: where the statements after the test are
    """

    condition:ASTNode
    jump:ASTNode
    stop:int


Shape = tuple[ASTNode, int, str]
"""
What tests joined are: when what follows them is done, where that starts, and
the label that is jumped to over it.
"""


class Raiser:
    """
    Raises one function, once.
    """

    def __init__(
        self,
        vocabulary:Vocabulary,
        unsigned:frozenset[str]|None=None,
        shapes:Any=None,
    ) -> None:
        """
        Get ready.

        Args:
            vocabulary: what the processor's instructions are
            unsigned: the variables that are known to have no sign
            shapes: for a processor that has loops to read as one statement,
                    what makes the reader of them, given the vocabulary, the
                    body, the jumps and the labels, and the unsigned
        """
        self._words:Vocabulary = vocabulary
        self._unsigned:frozenset[str]|None = unsigned
        self._make_shapes:Any = shapes
        self._shapes:Any = None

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

            if (self._make_shapes is not None):
                self._shapes = self._make_shapes(
                    self._words,
                    self._body,
                    self._jumps,
                    self._labels,
                    self._unsigned,
                )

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
                if (isinstance(found[0], list)):
                    ret.extend(found[0])
                elif (found[0] is not None):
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
        shaped:Raised|None = None

        if (self._shapes is not None):
            shaped = self._shapes.shape(number, end)

        if (self._words.is_no_work(node, number == len(self._body) - 1)):
            ret = (None, 1)
        elif (shaped is not None):
            ret = shaped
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
        variable:ASTNode|None = None

        if ((token is not None) and (token.kind == LOAD)):
            variable = self._words.variable(token.written)

        if (variable is not None):
            ret = self._jumped_on(variable, self._body[number + 1])

        return ret

    def _jumped_on(self, variable:ASTNode, jump:ASTNode) -> ASTNode|None:
        """
        Read a jump as the comparison of what was loaded that it jumps on.

        Args:
            variable: what the accumulator holds
            jump: the conditional jump

        Returns:
            the comparison that holds when the jump is taken, or None
        """
        ret:ASTNode|None = None

        if (isinstance(jump, ASTCompareBranch)):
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

    def _tests(self, number:int, end:int) -> list[Test]:
        """
        Read the tests that run on from a place: a load of a variable and a
        jump, and each compare and jump after that of what is still in the
        accumulator, which is a range or a second test of the same variable.

        Args:
            number: where the first load is
            end: one past the last statement of the block

        Returns:
            each test, as far as they go
        """
        ret:list[Test] = []
        at:int = number
        variable:ASTNode|None = None

        while (at + 1 < end):
            found:ASTNode|None = None
            stop:int = at

            if (self._is_test(at, end)):
                found = self._condition(at)
                stop = at + 2

                if (found is not None):
                    variable = found.left

            if ((found is None) and (variable is not None) and (isinstance(
                self._body[at], ASTCompareBranch,
            ))):
                found = self._jumped_on(variable, self._body[at])
                stop = at + 1

            if (found is None):
                break

            ret.append(Test(found, self._body[stop - 1], stop))
            at = stop

        return ret

    def _shape_of(self, tests:list[Test]) -> Shape|None:
        """
        Say when what follows tests is done: each test but the last jumps
        either over the block, when it is not met, or to the start of it,
        where it alone is enough, and the last jumps over it.

        Args:
            tests: the tests, in order

        Returns:
            the condition that holds when the block is done, where it starts
            and the name of the label it is jumped over to; or None where
            the jumps are none of those
        """
        last:Test = tests[-1]
        skip:str = last.jump.target.name
        start:int = last.stop
        holds:ASTNode = _reversed(last.condition)
        has_start_label:bool = False
        ret:Shape|None = (holds, start, skip)

        for each in reversed(tests[:-1]):
            target:str = each.jump.target.name

            if (target == skip):
                holds = ASTBinaryOperation(
                    Operator.AND,
                    _reversed(each.condition),
                    holds,
                )
            elif (self._is_start_label(target, tests)):
                has_start_label = True
                holds = ASTBinaryOperation(
                    Operator.OR,
                    each.condition,
                    holds,
                )
            else:
                ret = None
                break

        if (ret is not None):
            ret = (holds, start + (1 if (has_start_label) else 0), skip)

        return ret

    def _is_start_label(self, name:str, tests:list[Test]) -> bool:
        """
        Say whether a label is just after the tests, and jumped to only from
        them: where a block that tests joined by `or` starts.

        Args:
            name: the label
            tests: the tests

        Returns:
            True when it is
        """
        stop:int = tests[-1].stop
        first:int = tests[0].stop - 1
        ret:bool = (
            (self._labels.get(name) == stop) and
            (all(
                (first <= jump < stop)
                for jump in self._jumps.get(name, [])
            ))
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
        Read tests and a branch forward over what is done when they hold,
        and its else where the block ends in a jump over another. Of the
        tests that run on, the most that make an if are used.

        Args:
            number: where the first load is
            end: one past the last statement of the block

        Returns:
            the if and how many statements, or None
        """
        ret:Raised|None = None
        tests:list[Test] = self._tests(number, end)

        for count in range(len(tests), 0, -1):
            if (ret is None):
                ret = self._if_of(number, tests[:count], end)

        return ret

    def _if_of(
        self,
        number:int,
        tests:list[Test],
        end:int,
    ) -> Raised|None:
        """
        Make an if of these tests and the statements to the label they jump
        over.

        Args:
            number: where the first load is
            tests: the tests
            end: one past the last statement of the block

        Returns:
            the if and how many statements, or None
        """
        ret:Raised|None = None
        shape:Shape|None = self._shape_of(tests)

        if (shape is not None):
            holds, start, skip = shape
            skipped:int|None = self._labels.get(skip)

            if ((skipped is not None) and (
                (start < skipped <= end) and
                (self._only_inside(skip, tests[-1].stop - 1, skipped))
            )):
                ret = self._made_if(number, holds, start, skipped, end)

        return ret

    def _made_if(
        self,
        number:int,
        holds:ASTNode,
        start:int,
        skipped:int,
        end:int,
    ) -> Raised|None:
        """
        Make an if of the statements between a branch and its label.

        Args:
            number: where the first load is
            holds: when the statements are done
            start: where the statements start
            skipped: where the label the branch goes to is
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

        taken:list[ASTNode]|None = self._inner(start, then_end)

        if (other is not None):
            otherwise = self._inner(skipped + 1, other)

        if ((taken is not None) and (otherwise is not None)):
            made:ASTIf = ASTIf(holds)

            for statement in taken:
                made.add_node(statement)

            for statement in otherwise:
                made.add_otherwise(statement)

            count:int = (other if (other is not None) else skipped)
            ret = (made, _through(count, end) - number)

        return ret

    def _while(self, number:int, back:int, end:int) -> Raised|None:
        """
        Read a label, tests and a branch out, a block, and the jump back.

        Args:
            number: where the label is
            back: where the jump back to it is
            end: one past the last statement of the block it is in

        Returns:
            the while and how many statements, or None
        """
        ret:Raised|None = None
        tests:list[Test] = []

        if (self._is_test(number + 1, end)):
            tests = self._tests(number + 1, end)

        for count in range(len(tests), 0, -1):
            if (ret is None):
                ret = self._while_of(number, tests[:count], back, end)

        return ret

    def _while_of(
        self,
        number:int,
        tests:list[Test],
        back:int,
        end:int,
    ) -> Raised|None:
        """
        Make a while of these tests, the block after them and the jump back.

        Args:
            number: where the label is
            tests: the tests
            back: where the jump back is
            end: one past the last statement of the block it is in

        Returns:
            the while and how many statements, or None
        """
        ret:Raised|None = None
        shape:Shape|None = self._shape_of(tests)

        if (shape is not None):
            holds, start, skip = shape
            out:int|None = self._labels.get(skip)

            if ((out == back + 1) and (out <= end) and (
                self._only_inside(skip, tests[-1].stop - 1, out)
            ) and (start <= back)):
                inner:list[ASTNode]|None = self._inner(start, back)

                if (inner is not None):
                    made:ASTWhile = ASTWhile(holds)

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
            self._chained,
            self._in_memory,
            self._copied,
            self._pushed,
            self._pulled,
        ):
            if (ret is None):
                ret = matcher(tokens)

        return ret

    def _chained(self, tokens:list[Token]) -> Raised|None:
        """
        Read a load, one or more steps of the accumulator, and a store: a
        formula worked left to right, `into = a + b - c & d`. A step is an
        operation of a variable or a number, an add or subtract that carries
        with the carry made ready for it, or a run of increments or
        decrements.

        Args:
            tokens: the next statements

        Returns:
            the statement, or None
        """
        ret:Raised|None = None
        carry:str|None = None
        start:int = 0

        # An add may clear the carry before it loads.
        if ((len(tokens) > 0) and (tokens[0].kind in (CLEAR, SET))):
            carry = tokens[0].kind
            start = 1

        if ((len(tokens) > start) and (tokens[start].kind == LOAD)):
            left:ASTNode|None = self._words.value(tokens[start].written)
            at:int = start + 1
            steps:int = 0

            while ((left is not None) and (at < len(tokens))):
                carry, left, used = self._stepped_by(tokens, at, carry, left)

                if (used == 0):
                    break

                at += used
                steps += 1

            if ((left is not None) and (steps > 0) and (carry is None) and (
                at < len(tokens)) and (tokens[at].kind == STORE
            )):
                into:ASTNode|None = self._words.variable(tokens[at].written)

                if (into is not None):
                    ret = (ASTAssignment(into, left), at + 1)

        return ret

    def _stepped_by(
        self,
        tokens:list[Token],
        at:int,
        carry:str|None,
        left:ASTNode,
    ) -> tuple[str|None, ASTNode|None, int]:
        """
        Read one step of a formula, and work it into what is held.

        Args:
            tokens: the statements
            at: where the step is
            carry: what the carry was made ready as: CLEAR, SET or None
            left: what the accumulator holds, as a formula

        Returns:
            the carry now, the formula now (None where the step is wrong)
            and how many statements the step was, none where it is not one
        """
        token:Token = tokens[at]
        right:ASTNode|None = None
        used:int = 1
        now:str|None = carry
        formula:ASTNode|None = left

        if (token.kind in (CLEAR, SET)):
            now = token.kind
        elif (token.kind in (ADD_CARRY, SUBTRACT_CARRY, OPERATION)):
            wanted:str|None = None

            if (token.kind != OPERATION):
                wanted = CLEAR if (token.kind == ADD_CARRY) else SET
                now = None

            right = self._words.value(token.written)
            formula = None

            if ((carry == wanted) and (right is not None) and (
                token.operator is not None
            )):
                formula = ASTBinaryOperation(token.operator, left, right)
            else:
                used = 0
        elif (token.kind == STEP):
            while (
                (at + used < len(tokens)) and
                (tokens[at + used].kind == STEP) and
                (tokens[at + used].operator == token.operator)
            ):
                used += 1

            formula = ASTBinaryOperation(
                token.operator, left, ASTNumber(used),
            )
        else:
            used = 0

        return (now, formula, used)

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
