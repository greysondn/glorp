"""
Classes: which method runs, and a function made of it for the actual type.

Once every name is written in full, each call of a method is a call of a
function that takes the instance by reference as `self`. Which method runs
is decided here, by the actual type of what it is called on, which is known
because an instance is a map variable with a declared type: the language has
no virtual calls, and a type that cannot be told is a build error, never a
jump table. A function is made for each type a method runs for, and for each
type a function that takes a class is given; they are placed in free space
as any function no patch binds is. A class is the
class it is declared as; a method is found in the order Python's C3
linearization makes of its bases, and `Super.foo(self)` is the next class
after the one it is written in, in the order of the actual type's. See
docs/language-todo.md, section 4.
"""

import copy
from collections.abc import Mapping

from glorp import (
    names,
    primitives,
)
from glorp.lexparse.ast import (
    AST,
    SELF_NAME,
    SUPER_NAME,
    ASTAssignment,
    ASTBinaryOperation,
    ASTClass,
    ASTFunctionCall,
    ASTFunctionDef,
    ASTIf,
    ASTList,
    ASTMember,
    ASTNode,
    ASTNumber,
    ASTReference,
    ASTReturn,
    ASTSubscript,
    ASTUnaryOperation,
    ASTWhile,
    REFERENCE_MARK,
    Operator,
    REFERENCE_WORD,
    RECEIVER,
    UNTRACEABLE,
    array_parts,
    pointer_to,
    statements_in,
)

SEPARATOR:str = "."
"""
What joins a module's name and a name in it.
"""

NAMESPACE_MARK:str = "::"
"""
What the map writes between a module's name and a struct's.
"""

DEEPEST_METHOD:int = 32
"""
How deep methods may call one another, so that a mistake cannot run out of
stack.
"""

PYTHON_NOTE:str = (
    "(glorp writes Python's shape but decides this when building, from the " +
    "declared type of what it is called on, not when the program runs)"
)
"""
What is said where Python would have waited to run.
"""


def expand(
    trees:Mapping[str, AST],
    instances:Mapping[str, tuple[str, int, str]],
) -> None:
    """
    Make each call of a method a call of a function made for the actual
    type, and each static function of a class a function of its own.

    Args:
        trees: each module's text, read, by its full name, with every name
               in it written in full; changed where they stand
        instances: each variable of the map that is typed, by its full name
                   in source: its type as the map wrote it, its length and
                   where it was written

    Raises:
        ValueError: when a class cannot be ordered, two methods of one name
                    do not take the same, a call cannot be told which method
                    it runs, or a method is not one that can be laid out
    """
    hierarchy:_Hierarchy = _Hierarchy(trees)

    if (len(hierarchy.classes) == 0):
        return

    hierarchy.check()

    expander:_Expander = _Expander(hierarchy, trees, instances)
    expander.statics(trees)

    for module, tree in trees.items():
        for function in list(tree.body):
            expander.function(module, function)

    for module, function in expander.made:
        trees[module].body.append(function)


class _Hierarchy:
    """
    Every struct and class, and the order each class's methods are found in.
    """

    def __init__(self, trees:Mapping[str, AST]) -> None:
        """
        Gather the structs and classes.

        Args:
            trees: each module's text, by its full name
        """
        self.by_name:dict[str, ASTClass] = {}
        self.bases:dict[str, list[str]] = {}
        self.classes:set[str] = set()
        self.module_of:dict[str, str] = {}
        self._orders:dict[str, list[str]] = {}
        self._parts:dict[str, dict[tuple[str, ...], dict[str, str]]] = {}

        for module, tree in trees.items():
            own:set[str] = {struct.name for struct in tree.structs}

            for struct in tree.structs:
                full:str = _joined(module, struct.name)
                self.by_name[full] = struct
                self.module_of[full] = module
                self.bases[full] = [
                    _joined(module, base) if (base in own) else base
                    for base in struct.bases
                ]

                self.classes.add(full)

    def has_methods(self, name:str) -> bool:
        """
        Say whether a class has a method, its own or one it inherits.

        Args:
            name: the class

        Returns:
            whether it does
        """
        ret:bool = any(
            len(self.by_name[each].methods) > 0
            for each in self.order(name)
        )

        return ret

    def check(self) -> None:
        """
        Order every class, and check that methods that share a name take
        the same.

        Raises:
            ValueError: when a class cannot be ordered, or two methods that
                        are one's override take different parameters
        """
        for name in sorted(self.classes):
            self.order(name)

        for name in sorted(self.classes):
            self._check_agree(name)

    def order(self, name:str) -> list[str]:
        """
        Find the order a class's methods are found in: the class, then its
        bases by Python's C3 linearization.

        Args:
            name: the class's full name

        Returns:
            the class and every ancestor, first found first

        Raises:
            ValueError: when a base is not a struct or class, a class is
                        its own ancestor, or no consistent order exists
        """
        return self._ordered(name, [])

    def _ordered(self, name:str, chain:list[str]) -> list[str]:
        """
        Order a class, with the classes being ordered kept to find a loop.

        Args:
            name: the class
            chain: the classes being ordered

        Returns:
            the order

        Raises:
            ValueError: as `order` says
        """
        if (name in self._orders):
            return self._orders[name]

        if (name in chain):
            raise ValueError(
                f"{name} is its own ancestor: {' > '.join([*chain, name])}"
            )

        for base in self.bases[name]:
            if (base not in self.by_name):
                raise ValueError(
                    f"{name} is a child of {base}, which is no class"
                )

        sequences:list[list[str]] = [
            list(self._ordered(base, [*chain, name]))
            for base in self.bases[name]
        ]
        sequences.append(list(self.bases[name]))

        ret:list[str] = [name]

        while (any(len(sequence) > 0 for sequence in sequences)):
            chosen:str|None = None

            for sequence in sequences:
                if (len(sequence) == 0):
                    continue

                head:str = sequence[0]

                # A head is chosen unless it is behind another in some tail.
                if (
                    (chosen is None) and
                    (all(head not in other[1:] for other in sequences))
                ):
                    chosen = head

            if (chosen is None):
                raise ValueError(
                    f"{name} cannot be ordered: no order of " +
                    f"({', '.join(self.bases[name])}) keeps each base's own " +
                    "(Python's C3 order, which glorp uses, refuses it too): " +
                    "write the bases in another order"
                )

            ret.append(chosen)

            for sequence in sequences:
                if ((len(sequence) > 0) and (sequence[0] == chosen)):
                    del sequence[0]

        self._orders[name] = ret

        return ret

    def _check_agree(self, name:str) -> None:
        """
        Check that the methods of one name that a class's order holds take
        the same parameters, types and result.

        Args:
            name: the class

        Raises:
            ValueError: when two differ
        """
        seen:dict[str, tuple[str, tuple]] = {}

        for each in self.order(name):
            struct:ASTClass = self.by_name[each]

            for method in struct.methods:
                shape:tuple = _shape_of(method)

                if (method.name not in seen):
                    seen[method.name] = (each, shape)
                elif (seen[method.name][1] != shape):
                    raise ValueError(
                        f"{seen[method.name][0]}.{method.name} and " +
                        f"{each}.{method.name} are both found in " +
                        f"{name}, and take {_describe(seen[method.name][1])} " +
                        f"and {_describe(shape)}: an override cannot change " +
                        "the parameters, their types or the result"
                    )

    def find(
        self,
        concrete:str,
        name:str,
        after:str|None=None,
    ) -> tuple[str, ASTFunctionDef, bool]|None:
        """
        Find which method a name is, in the order of a class.

        Args:
            concrete: the actual type, a class's full name
            name: the method's name
            after: a class to start after in the order, or None for the
                   start of it

        Returns:
            the class it is found in, the function, and whether it is a
            static function; or None when none is
        """
        ret:tuple[str, ASTFunctionDef, bool]|None = None
        order:list[str] = self.order(concrete)
        started:bool = (after is None)

        for each in order:
            if (not started):
                started = (each == after)

                continue

            struct:ASTClass = self.by_name[each]

            if (ret is None):
                for method in struct.methods:
                    if (method.name == name):
                        ret = (each, method, False)

                for function in struct.static_functions:
                    if ((function.name == name) and (ret is None)):
                        ret = (each, function, True)

        return ret

    def field_name(
        self,
        concrete:str,
        definer:str,
        field:str,
    ) -> str:
        """
        Find what a field of a class is called in a class that inherits it,
        which is its own name unless an earlier base took it.

        Args:
            concrete: the actual type
            definer: the class whose method names the field
            field: the field, as the method writes it

        Returns:
            its name in the actual type, possibly with a base's name in
            front

        Raises:
            ValueError: when the class and its bases have no such field
        """
        parts:dict[tuple[str, ...], dict[str, str]] = self._parts_of(concrete)
        ret:str|None = None
        start:tuple[str, ...]|None = None

        for path in parts:
            if ((start is None) and (path[-1] == definer)):
                start = path

        if (start is not None):
            for path, names in parts.items():
                if (
                    (ret is None) and
                    (path[:len(start)] == start) and
                    (field in names)
                ):
                    ret = names[field]

        if (ret is None):
            raise ValueError(
                f"{definer} has no field {field}, in its own or its bases"
            )

        return ret

    def _parts_of(
        self,
        name:str,
    ) -> dict[tuple[str, ...], dict[str, str]]:
        """
        Work out what each part of a class's layout calls its fields: the
        class's own, and each base, in the order they are placed. A name an
        earlier part took is written with the base's name in front, as the
        layout writes it.

        Args:
            name: the class

        Returns:
            the names of each part's own fields, by the part's path of
            classes from this one
        """
        if (name in self._parts):
            return self._parts[name]

        ret:dict[tuple[str, ...], dict[str, str]] = {}
        taken:set[str] = set()

        for number, base in enumerate(self.bases[name]):
            before:set[str] = set(taken)

            for path, names in self._parts_of(base).items():
                renamed:dict[str, str] = {}

                for field, written in names.items():
                    final:str = written

                    if ((number > 0) and (written in before)):
                        final = f"{base}{SEPARATOR}{written}"

                    renamed[field] = final
                    taken.add(final)

                ret[(name, *path)] = renamed

        own:dict[str, str] = {
            field.name: field.name for field in self.by_name[name].fields
        }
        taken.update(own)
        ret[(name,)] = own
        self._parts[name] = ret

        return ret


class _Context:
    """
    What the body being worked on is: which type `self` is, and which type
    each of its parameters that is a class has.
    """

    def __init__(
        self,
        concrete:str|None,
        definer:str|None,
        types:Mapping[str, str],
        name:str,
    ) -> None:
        """
        Make a context.

        Args:
            concrete: the actual type of `self`, or None outside a method
            definer: the class the method is written in, or None
            types: the actual type of each parameter that is a class, by
                   the parameter's name
            name: the function's name, for an error
        """
        self.concrete:str|None = concrete
        self.definer:str|None = definer
        self.types:Mapping[str, str] = types
        self.name:str = name


class _Expander:
    """
    Turns each call of a method into a call of a function made for the
    actual type, and makes those functions.
    """

    def __init__(
        self,
        hierarchy:_Hierarchy,
        trees:Mapping[str, AST],
        instances:Mapping[str, tuple[str, int, str]],
    ) -> None:
        """
        Make an expander.

        Args:
            hierarchy: every struct and class
            trees: each module's text
            instances: the map's typed variables
        """
        self.h:_Hierarchy = hierarchy
        self.instances:dict[str, str] = {}
        self.arrays:dict[str, str] = {}
        self.made:list[tuple[str, ASTFunctionDef]] = []
        self._functions:dict[str, tuple[str, ASTFunctionDef]] = {}
        self._clones:dict[tuple, str] = {}
        self._taken:set[str] = set()
        self._module:str = ""
        self._current_parameters:list = []
        self._pointers:set[str] = set()
        self._statics:dict[str, str] = {}

        for module, tree in trees.items():
            for function in tree.body:
                full:str = names.qualified(module, function.name)
                self._functions[full] = (module, function)
                self._taken.add(full)

        for symbol, (written, _, _) in instances.items():
            counted:tuple[str, tuple[int|None, ...]]|None = array_parts(
                written,
            )

            if (counted is not None):
                found:str = counted[0].replace(NAMESPACE_MARK, SEPARATOR)

                if (found in hierarchy.by_name):
                    self.arrays[symbol] = found
            else:
                found = written.replace(NAMESPACE_MARK, SEPARATOR)

                if (found in hierarchy.by_name):
                    self.instances[symbol] = found

    def statics(self, trees:Mapping[str, AST]) -> None:
        """
        Make each static function of a class a function of its own, named
        with the class's name in front.

        Args:
            trees: each module's text
        """
        for module, tree in trees.items():
            for struct in tree.structs:
                for function in struct.static_functions:
                    made:ASTFunctionDef = copy.deepcopy(function)
                    made.name = self._unique(
                        module,
                        f"{struct.name}_{function.name}",
                    )
                    made.namespace = module
                    self._statics[
                        f"{module}{SEPARATOR}{struct.name}{SEPARATOR}" +
                        function.name
                    ] = names.qualified(module, made.name)
                    self.made.append((module, made))
                    self._with_parameters(
                        module,
                        made,
                        _Context(None, None, {}, made.name),
                    )

    def function(self, module:str, function:ASTFunctionDef) -> None:
        """
        Work on the method calls in a function as it is written.

        Args:
            module: the function's module
            function: the function, changed where it stands

        Raises:
            ValueError: as `expand` says
        """
        self._with_parameters(
            module,
            function,
            _Context(None, None, {}, function.name),
        )

    def _work(
        self,
        module:str,
        function:ASTFunctionDef,
        ctx:_Context,
    ) -> None:
        """
        Work on the method calls in one function.

        Args:
            module: its module
            function: the function, changed where it stands
            ctx: what it is
        """
        before:str = self._module
        self._module = module
        function.body = self._block(function.body, ctx)
        self._module = before

    def _block(
        self,
        block:list[ASTNode],
        ctx:_Context,
    ) -> list[ASTNode]:
        """
        Work on the method calls in a block.

        Args:
            block: the statements
            ctx: what the function is

        Returns:
            the statements
        """
        ret:list[ASTNode] = []

        for node in block:
            match node:
                case ASTAssignment():
                    node.target = self._expr(node.target, ctx)

                    if (node.value is not None):
                        node.value = self._expr(node.value, ctx)
                case ASTReturn():
                    if (node.value is not None):
                        node.value = self._expr(node.value, ctx)
                case ASTIf():
                    node.condition = self._expr(node.condition, ctx)
                    node.body = self._block(node.body, ctx)
                    node.otherwise = self._block(node.otherwise, ctx)
                case ASTWhile():
                    node.condition = self._expr(node.condition, ctx)
                    node.body = self._block(node.body, ctx)
                case ASTFunctionCall():
                    node = self._expr(node, ctx)
                case _:
                    pass

            ret.append(node)

        return ret

    def _expr(self, node:ASTNode, ctx:_Context) -> ASTNode:
        """
        Work on the method calls in an expression, and write the fields of
        `self` as the fields of the instance that is passed in.

        Args:
            node: the expression
            ctx: what the function is

        Returns:
            the expression

        Raises:
            ValueError: as `expand` says
        """
        ret:ASTNode = node

        match node:
            case ASTReference():
                ret = self._named(node, ctx)
            case ASTSubscript():
                node.base = self._expr(node.base, ctx)
                node.index = self._expr(node.index, ctx)
            case ASTMember():
                node.base = self._expr(node.base, ctx)
            case ASTUnaryOperation() | ASTBinaryOperation():
                called:ASTNode|None = self._operator_call(node, ctx)

                if (called is not None):
                    ret = called
                elif (isinstance(node, ASTUnaryOperation)):
                    node.operand = self._expr(node.operand, ctx)
                else:
                    node.left = self._expr(node.left, ctx)
                    node.right = self._expr(node.right, ctx)
            case ASTList():
                node.elements = [
                    self._expr(each, ctx) for each in node.elements
                ]
            case ASTFunctionCall() if (node.name == REFERENCE_WORD):
                # What is passed on by reference is the instance itself.
                if (
                    (isinstance(node.arguments[0], ASTReference)) and
                    (node.arguments[0].name == SELF_NAME)
                ):
                    pass
                else:
                    node.arguments = [
                        self._expr(each, ctx) for each in node.arguments
                    ]
            case ASTFunctionCall():
                ret = self._call(node, ctx)
            case _:
                pass

        return ret

    def _operand_class(self, operand:ASTNode, ctx:_Context) -> str|None:
        """
        Say which class an operand is an instance of, when it is a name or
        an element of an array of the map. A field of one is not looked at.

        Args:
            operand: the operand
            ctx: what the function is

        Returns:
            the class's full name, or None when the operand is not an
            instance of a class that is known here
        """
        ret:str|None = None

        if (isinstance(operand, (ASTReference, ASTSubscript))):
            ret = self._class_of(self._type_of_place(operand, ctx))

        return ret

    def _operator_call(
        self,
        node:ASTUnaryOperation|ASTBinaryOperation,
        ctx:_Context,
    ) -> ASTNode|None:
        """
        Make an operator on an instance of a class a call of the method it
        stands for: `a + b` is `a.add(b)`, and the comparisons that have no
        method of their own are made of `is_eq` and `less`. The left
        operand's class is the one that is asked. A comparison is a test of
        what the method gives back, which has to be a `Bool`.

        Args:
            node: the operation
            ctx: what the function is

        Returns:
            the call, as it is to be, or None when the operator is not on an
            instance of a class

        Raises:
            ValueError: when the class has no such method, a method that
                        compares gives back no `Bool`, or an operator that
                        swaps its operands has no class on its right
        """
        ret:ASTNode|None = None
        method:primitives.OperatorMethod|None = None

        if (isinstance(node, ASTUnaryOperation)):
            operand:ASTNode = node.operand

            if (node.operator in primitives.UNARY_METHODS):
                method = primitives.OperatorMethod(
                    primitives.UNARY_METHODS[node.operator], False, False
                )
        else:
            operand = node.left
            method = primitives.OPERATOR_METHODS.get(node.operator)

        concrete:str|None = self._operand_class(operand, ctx)

        if ((method is not None) and (concrete is not None)):
            receiver:ASTNode = operand
            given:list[ASTNode] = []

            if (isinstance(node, ASTBinaryOperation)):
                given = [node.right]

                if (method.swapped):
                    receiver = node.right
                    given = [node.left]
                    concrete = self._operand_class(receiver, ctx)

                    if (concrete is None):
                        raise ValueError(
                            f"{ctx.name}: {node.operator.value} is made of " +
                            f"{method.name} with its operands the other way " +
                            "round, so the class on its right is the one " +
                            "asked: write it with the class on the left"
                        )

            found:tuple[str, ASTFunctionDef, bool]|None = self.h.find(
                concrete, method.name
            )

            if ((found is None) or (found[2])):
                raise ValueError(
                    f"{ctx.name}: {_short(concrete)} has no method " +
                    f"{method.name}, so {node.operator.value} is not " +
                    "defined on it"
                )

            call:ASTFunctionCall = ASTFunctionCall(
                ASTReference(method.name), given
            )
            call.annotations[RECEIVER] = receiver
            ret = self._call(call, ctx)

            if (node.operator in primitives.COMPARING):
                if (found[1].result != "Bool"):
                    raise ValueError(
                        f"{ctx.name}: {method.name} of {_short(concrete)} " +
                        "makes a comparison, so it gives back a Bool"
                    )

                ret = ASTBinaryOperation(
                    Operator.EQUAL if (method.negated) else Operator.NOT_EQUAL,
                    ret,
                    ASTNumber(0),
                )

        return ret

    def _named(self, node:ASTReference, ctx:_Context) -> ASTNode:
        """
        Write a field of `self` as the field of the instance, by the name
        it has in the actual type.

        Args:
            node: the name
            ctx: what the function is

        Returns:
            the name, or what it stands for

        Raises:
            ValueError: when `self` is used by itself
        """
        ret:ASTNode = node
        head, _, rest = node.name.partition(SEPARATOR)

        if ((head == SELF_NAME) and (ctx.concrete is not None)):
            if (rest == ""):
                raise ValueError(
                    f"{ctx.name}: {SELF_NAME} is the instance's address, " +
                    f"which is passed on as {REFERENCE_MARK}{SELF_NAME}, " +
                    "and is no value of its own"
                )

            first, _, tail = rest.partition(SEPARATOR)
            written:str = self.h.field_name(
                ctx.concrete,
                ctx.definer,
                first,
            )

            if (tail != ""):
                written = f"{written}{SEPARATOR}{tail}"

            ret = ASTReference(f"{SELF_NAME}{SEPARATOR}{written}")

        return ret

    def _call(self, node:ASTFunctionCall, ctx:_Context) -> ASTNode:
        """
        Make a call of a method a call of the function for the actual
        type, and a call of a function that takes a class one for the
        actual type given.

        Args:
            node: the call
            ctx: what the function is

        Returns:
            the call, as it is to be

        Raises:
            ValueError: as `expand` says
        """
        ret:ASTNode = node
        target:tuple[ASTNode, str, str, str|None]|None = self._target(
            node,
            ctx,
        )

        if (target is not None):
            place, concrete, name, after = target
            found:tuple[str, ASTFunctionDef, bool]|None = self.h.find(
                concrete,
                name,
                after,
            )

            if (found is None):
                self._refuse_missing(concrete, name, after, node.name)

            definer, function, static = found
            arguments:list[ASTNode] = [
                self._expr(argument, ctx) for argument in node.arguments
            ]

            if (static):
                ret = ASTFunctionCall(
                    ASTReference(self._statics[
                        f"{definer}{SEPARATOR}{name}"
                    ]),
                    arguments,
                )
            else:
                ret = ASTFunctionCall(
                    ASTReference(self._clone(concrete, definer, function)),
                    [
                        ASTFunctionCall(
                            ASTReference(REFERENCE_WORD),
                            [place],
                        ),
                        *arguments,
                    ],
                )
        else:
            node.arguments = [
                self._expr(argument, ctx) for argument in node.arguments
            ]

            if (node.name in self._statics):
                ret = ASTFunctionCall(
                    ASTReference(self._statics[node.name]),
                    node.arguments,
                )
            elif (node.name in self._functions):
                ret = self._specialised(node, ctx)
            elif (self._is_unknown(node, ctx)):
                node.annotations[UNTRACEABLE] = (
                    f"{ctx.name}: the type of {node.name.partition('.')[0]} " +
                    "is not known here, so which " +
                    f"{node.name.partition('.')[2]} runs cannot be told: " +
                    "it is passed in as a class, which may be any of its " +
                    "children. Call the function with an instance in the " +
                    f"map, and it is made for that type {PYTHON_NOTE}"
                )

        return ret

    def _is_unknown(self, node:ASTFunctionCall, ctx:_Context) -> bool:
        """
        Say whether a call is of a method of a parameter whose class is not
        known here.

        Args:
            node: the call
            ctx: what the function is

        Returns:
            whether it is
        """
        head:str = node.name.partition(SEPARATOR)[0]
        ret:bool = ((head in self._pointers) and (SEPARATOR in node.name))

        for parameter in self._current_parameters:
            if (
                (parameter.name == head) and
                (SEPARATOR in node.name) and
                (self._class_of(parameter.type) is not None)
            ):
                ret = True

        return ret

    def _class_of(self, type_:str|None) -> str|None:
        """
        Say which class a parameter's type is.

        Args:
            type_: the parameter's type as written, or None

        Returns:
            the class's full name, or None when it is of none
        """
        ret:str|None = None

        if (type_ is not None):
            held:str = type_.removeprefix(REFERENCE_MARK)

            if (held in self.h.classes):
                ret = held

        return ret

    def _specialised(
        self,
        node:ASTFunctionCall,
        ctx:_Context,
    ) -> ASTNode:
        """
        Call a function that takes a class as the function made for the
        actual class each argument is.

        Args:
            node: the call
            ctx: what the function it is in is

        Returns:
            the call, of the made function, or as it was where an
            argument's class is not known
        """
        module, function = self._functions[node.name]
        ret:ASTNode = node
        types:dict[str, str] = {}
        is_known:bool = True
        is_needed:bool = False

        for parameter, argument in zip(function.parameters, node.arguments):
            declared:str|None = self._class_of(parameter.type)

            if (declared is not None):
                actual:str|None = self._type_of_given(argument, ctx)

                if (actual is None):
                    is_known = False
                elif (declared in self.h.order(actual)):
                    types[parameter.name] = actual
                    is_needed = (
                        (is_needed) or
                        (actual != declared) or
                        (self.h.has_methods(actual))
                    )
                else:
                    # It is no child of what is taken: the checker says so.
                    is_known = False

        # A function given just what it says, with no method to choose, is
        # the one function as it is written.
        if ((is_needed) and (is_known)):
            ret = ASTFunctionCall(
                ASTReference(self._specialise(module, function, types)),
                node.arguments,
            )

        return ret

    def _type_of_given(
        self,
        argument:ASTNode,
        ctx:_Context,
    ) -> str|None:
        """
        Say which class an argument given by reference is.

        Args:
            argument: what is given, as `&place`
            ctx: what the function it is in is

        Returns:
            the class's full name, or None when it is not known
        """
        ret:str|None = None

        if (
            (isinstance(argument, ASTFunctionCall)) and
            (argument.name == REFERENCE_WORD)
        ):
            ret = self._type_of_place(argument.arguments[0], ctx)

        return ret

    def _type_of_place(self, place:ASTNode, ctx:_Context) -> str|None:
        """
        Say which class an instance is.

        Args:
            place: a name, or an element of an array of the map
            ctx: what the function it is in is

        Returns:
            the class's full name, or None when it is not known
        """
        ret:str|None = None

        if (isinstance(place, ASTReference)):
            if ((place.name == SELF_NAME) and (ctx.concrete is not None)):
                ret = ctx.concrete
            elif (place.name in ctx.types):
                ret = ctx.types[place.name]
            else:
                ret = self.instances.get(place.name)
        else:
            root:ASTNode = place

            while (isinstance(root, (ASTSubscript, ASTMember))):
                root = root.base

            if (isinstance(root, ASTReference)):
                ret = self.arrays.get(root.name)

        return ret

    def _specialise(
        self,
        module:str,
        function:ASTFunctionDef,
        types:Mapping[str, str],
    ) -> str:
        """
        Make a function for the actual classes it is given, once.

        Args:
            module: its module
            function: the function
            types: the class each parameter that is a class is given

        Returns:
            the made function's full name
        """
        key:tuple = (
            module,
            function.name,
            tuple(sorted(types.items())),
        )

        if (key not in self._clones):
            made:ASTFunctionDef = copy.deepcopy(function)
            shorts:str = "_".join(
                _short(types[each]) for each in sorted(types)
            )
            made.name = self._unique(module, f"{function.name}_{shorts}")

            for parameter in made.parameters:
                if (parameter.name in types):
                    parameter.type = f"{REFERENCE_MARK}{types[parameter.name]}"

            self._clones[key] = names.qualified(module, made.name)
            self.made.append((module, made))
            self._with_parameters(
                module,
                made,
                _Context(None, None, types, made.name),
            )

        return self._clones[key]

    def _clone(
        self,
        concrete:str,
        definer:str,
        method:ASTFunctionDef,
    ) -> str:
        """
        Make a method into a function for the actual type, once: it takes
        the instance by reference, as `self`, and its fields are the actual
        type's.

        Args:
            concrete: the actual type
            definer: the class the method is written in
            method: the method

        Returns:
            the made function's full name
        """
        key:tuple = (concrete, definer, method.name)
        module:str = self.h.module_of[definer]

        if (key not in self._clones):
            made:ASTFunctionDef = copy.deepcopy(method)
            made.name = self._unique(
                module,
                "_".join((
                    _short(concrete),
                    _short(definer),
                    method.name,
                )),
            )
            made.namespace = module
            made.parameters[0].type = f"{REFERENCE_MARK}{concrete}"
            self._clones[key] = names.qualified(module, made.name)
            self.made.append((module, made))
            self._with_parameters(
                module,
                made,
                _Context(concrete, definer, {}, made.name),
            )

        return self._clones[key]

    def _with_parameters(
        self,
        module:str,
        function:ASTFunctionDef,
        ctx:_Context,
    ) -> None:
        """
        Work on a made function's calls, knowing its parameters.

        Args:
            module: its module
            function: the function
            ctx: what it is
        """
        before:list = self._current_parameters
        before_pointers:set[str] = self._pointers
        self._current_parameters = function.parameters
        self._pointers = set()

        for parameter in function.parameters:
            if (self._pointed_class(parameter.type) is not None):
                self._pointers.add(parameter.name)

        for node in statements_in(function.body):
            if (
                (isinstance(node, ASTAssignment)) and
                (self._pointed_class(node.type) is not None)
            ):
                self._pointers.add(node.target.name)

        # A class held by value is exactly the class it says it is.
        known:dict[str, str] = {
            parameter.name: parameter.type
            for parameter in function.parameters
            if (parameter.type in self.h.classes)
        }
        known.update({
            node.target.name: node.type
            for node in statements_in(function.body)
            if (
                (isinstance(node, ASTAssignment)) and
                (node.type in self.h.classes)
            )
        })
        ctx.types = {**ctx.types, **known}
        self._work(module, function, ctx)
        self._current_parameters = before
        self._pointers = before_pointers

    def _pointed_class(self, type_:str|None) -> str|None:
        """
        Say which class a pointer's type points at.

        Args:
            type_: a type as written, or None

        Returns:
            the class's full name, or None when it is no pointer to one
        """
        ret:str|None = None
        inner:str|None = pointer_to(type_ or "")

        if ((inner is not None) and (inner in self.h.classes)):
            ret = inner

        return ret

    def _unique(self, module:str, name:str) -> str:
        """
        Give a made function a name no other has.

        Args:
            module: its module
            name: the name it would have

        Returns:
            the name, with a number after it if that is taken
        """
        ret:str = name
        count:int = 1

        while (names.qualified(module, ret) in self._taken):
            count += 1
            ret = f"{name}_{count}"

        self._taken.add(names.qualified(module, ret))

        return ret

    def _target(
        self,
        node:ASTFunctionCall,
        ctx:_Context,
    ) -> tuple[ASTNode, str, str, str|None]|None:
        """
        Say whether a call is of a method, and of which instance and type.

        Args:
            node: the call
            ctx: what the function is

        Returns:
            what it is called on (a node), the actual type, the method's
            name and the class to look after (for `Super`); or None when
            it is no method's

        Raises:
            ValueError: when it is a method's but is not written right
        """
        ret:tuple[ASTNode, str, str, str|None]|None = None
        receiver:ASTNode|None = node.annotations.get(RECEIVER)

        if (receiver is not None):
            place:ASTNode = self._expr(copy.deepcopy(receiver), ctx)
            concrete:str|None = self._type_of_place(place, ctx)

            if (concrete is None):
                raise ValueError(
                    f"{ctx.name}: the type of what {node.name} is called " +
                    "on is not known here: only an element of an array of " +
                    f"classes in the map is {PYTHON_NOTE}"
                )

            ret = (place, concrete, node.name, None)
        elif (SEPARATOR in node.name):
            owner, _, name = node.name.rpartition(SEPARATOR)

            if (owner == SUPER_NAME):
                ret = self._super(node, ctx, name)
            else:
                concrete = self._type_of_place(ASTReference(owner), ctx)

                if (concrete is not None):
                    ret = (ASTReference(owner), concrete, name, None)

        return ret

    def _super(
        self,
        node:ASTFunctionCall,
        ctx:_Context,
        name:str,
    ) -> tuple[ASTNode, str, str, str|None]:
        """
        Read `Super.foo(self, ...)`: the next class's foo, in the order of
        the actual type.

        Args:
            node: the call
            ctx: what the function is
            name: the method

        Returns:
            as `_target` does, with the class to look after

        Raises:
            ValueError: when it is not in a method, or is not given self
        """
        if ((ctx.concrete is None) or (ctx.definer is None)):
            raise ValueError(
                f"{ctx.name}: {SUPER_NAME} is of a method, and is " +
                "written in one"
            )

        first:ASTNode|None = node.arguments[0] if (node.arguments) else None

        if (
            (not isinstance(first, ASTReference)) or
            (first.name != SELF_NAME)
        ):
            raise ValueError(
                f"{ctx.name}: {SUPER_NAME}.{name} is given {SELF_NAME} " +
                f"first, as {SUPER_NAME}.{name}({SELF_NAME}, ...)"
            )

        node.arguments = node.arguments[1:]

        return (ASTReference(SELF_NAME), ctx.concrete, name, ctx.definer)

    def _refuse_missing(
        self,
        concrete:str,
        name:str,
        after:str|None,
        written:str,
    ) -> None:
        """
        Say why no method is found.

        Args:
            concrete: the actual type
            name: the method
            after: the class looked after, for `Super`
            written: the call as written

        Raises:
            ValueError: always
        """
        if (after is not None):
            raise ValueError(
                f"{written}: no class after {after} in the order of " +
                f"{concrete} ({', '.join(self.h.order(concrete))}) has a " +
                f"{name}, so {SUPER_NAME} has nothing to run (a struct " +
                "has no methods)"
            )

        raise ValueError(
            f"{written}: {concrete} has no method {name}, in its own or in " +
            f"its bases ({', '.join(self.h.order(concrete)[1:])})"
        )


def _short(name:str) -> str:
    """
    Take the last part of a full name.

    Args:
        name: the name

    Returns:
        what follows its last dot
    """
    ret:str = name.rpartition(SEPARATOR)[2]

    return ret


def _joined(module:str, name:str) -> str:
    """
    Write a name in a module in full.

    Args:
        module: its module
        name: its name

    Returns:
        the two with a dot
    """
    ret:str = f"{module}{SEPARATOR}{name}"

    return ret


def _shape_of(function:ASTFunctionDef) -> tuple:
    """
    Say what a method takes and gives, without the name of its instance.

    Args:
        function: the method

    Returns:
        the types of its parameters after the instance, and its result
    """
    ret:tuple = (
        tuple(parameter.type for parameter in function.parameters[1:]),
        function.result,
    )

    return ret


def _describe(shape:tuple) -> str:
    """
    Say what a method takes and gives, for an error.

    Args:
        shape: as `_shape_of` makes it

    Returns:
        the words
    """
    types:str = ", ".join(str(each) for each in shape[0])
    ret:str = f"({types}) and gives {shape[1]}"

    return ret
