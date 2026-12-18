"""
Classes: which method runs, and its body laid out where it is called.

Once every name is written in full, each call of a method is replaced by a
copy of the method's body. Which method runs is decided here, by the actual
type of what it is called on, which is known because an instance is a map
variable with a declared type: the language has no virtual calls, and a type
that cannot be told is a build error, never a jump table. A class is the
class it is declared as; a method is found in the order Python's C3
linearization makes of its bases, and `Super.foo(self)` is the next class
after the one it is written in, in the order of the actual type's. See
docs/language-todo.md, section 4.
"""

import copy
from collections.abc import Mapping

from glorp.lexparse.ast import (
    AST,
    SELF_NAME,
    SUPER_NAME,
    ASTAssignment,
    ASTBinaryOperation,
    ASTClass,
    ASTFunctionCall,
    ASTFunctionDef,
    ASTGoto,
    ASTIf,
    ASTLabel,
    ASTList,
    ASTMember,
    ASTNode,
    ASTNumber,
    ASTReference,
    ASTReturn,
    ASTStruct,
    ASTSubscript,
    ASTUnaryOperation,
    ASTWhile,
    REFERENCE_WORD,
    RECEIVER,
    array_parts,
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
    Lay out each call of a method where it is, and make each static
    function of a class a function of its own.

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

    # A static function is a function with the class's name in front.
    for module, tree in trees.items():
        for struct in tree.structs:
            if (isinstance(struct, ASTClass)):
                for function in struct.static_functions:
                    made:ASTFunctionDef = copy.copy(function)
                    made.name = f"{struct.name}{SEPARATOR}{function.name}"
                    tree.body.append(made)

    expander:_Expander = _Expander(hierarchy, instances)

    for module, tree in trees.items():
        for function in tree.body:
            expander.function(module, function)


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
        self.by_name:dict[str, ASTStruct] = {}
        self.bases:dict[str, list[str]] = {}
        self.classes:set[str] = set()
        self._orders:dict[str, list[str]] = {}
        self._parts:dict[str, dict[tuple[str, ...], dict[str, str]]] = {}

        for module, tree in trees.items():
            own:set[str] = {struct.name for struct in tree.structs}

            for struct in tree.structs:
                full:str = _joined(module, struct.name)
                self.by_name[full] = struct
                self.bases[full] = [
                    _joined(module, base) if (base in own) else base
                    for base in struct.bases
                ]

                if (isinstance(struct, ASTClass)):
                    self.classes.add(full)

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
            struct:ASTStruct = self.by_name[each]

            if (not isinstance(struct, ASTClass)):
                continue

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

            struct:ASTStruct = self.by_name[each]

            if (isinstance(struct, ASTClass) and (ret is None)):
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
    Where a method's body is being laid out: what `self` is.
    """

    def __init__(
        self,
        place:ASTNode|None,
        concrete:str,
        definer:str,
        renames:Mapping[str, ASTNode],
        method:str,
    ) -> None:
        """
        Make a context.

        Args:
            place: what `self` stands for: the instance, or an element
            concrete: the actual type
            definer: the class the method is written in
            renames: each parameter and local of the method, and what it is
                     called, or is, in the body that it is laid out in
            method: its full name, for an error
        """
        self.place:ASTNode = place
        self.concrete:str = concrete
        self.definer:str = definer
        self.renames:Mapping[str, ASTNode] = renames
        self.method:str = method


class _Expander:
    """
    Lays out each method call in each function.
    """

    def __init__(
        self,
        hierarchy:_Hierarchy,
        instances:Mapping[str, tuple[str, int, str]],
    ) -> None:
        """
        Make an expander.

        Args:
            hierarchy: every struct and class
            instances: the map's typed variables
        """
        self.h:_Hierarchy = hierarchy
        self.instances:dict[str, str] = {}
        self.arrays:dict[str, str] = {}
        self._count:int = 0
        self._within:list[str] = []
        self._module:str = ""
        self._function:ASTFunctionDef|None = None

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

    def function(self, module:str, function:ASTFunctionDef) -> None:
        """
        Lay out the method calls in a function.

        Args:
            module: the function's module
            function: the function, changed where it stands

        Raises:
            ValueError: as `expand` says
        """
        self._module = module
        self._function = function
        function.body = self._block(function.body, None)

    def _block(
        self,
        block:list[ASTNode],
        ctx:_Context|None,
    ) -> list[ASTNode]:
        """
        Lay out the method calls in a block.

        Args:
            block: the statements
            ctx: what `self` is, in a method's body, else None

        Returns:
            the statements, with each method call's body in its place

        Raises:
            ValueError: as `expand` says
        """
        ret:list[ASTNode] = []

        for node in block:
            pre:list[ASTNode] = []

            match node:
                case ASTFunctionCall():
                    found:ASTNode|None = self._call(node, ctx, pre, False)

                    if (found is not None):
                        pre.append(found)
                case ASTAssignment():
                    node.target = self._expr(node.target, ctx, pre)

                    if (node.value is not None):
                        node.value = self._expr(node.value, ctx, pre)

                    pre.append(node)
                case ASTReturn():
                    if (node.value is not None):
                        node.value = self._expr(node.value, ctx, pre)

                    pre.append(node)
                case ASTIf() | ASTWhile():
                    node.condition = self._expr(node.condition, ctx, pre)

                    if (len(pre) > 0):
                        raise ValueError(
                            f"{self._where(ctx)}: a method called in a " +
                            "condition has to be only a value: its body is " +
                            "laid out before the statement, which would be " +
                            "once, and not as often as the condition is " +
                            "worked out"
                        )

                    if (isinstance(node, ASTIf)):
                        node.body = self._block(node.body, ctx)
                        node.otherwise = self._block(node.otherwise, ctx)
                    else:
                        node.body = self._block(node.body, ctx)

                    pre.append(node)
                case _:
                    pre.append(node)

            ret.extend(pre)

        return ret

    def _where(self, ctx:_Context|None) -> str:
        """
        Say where a body is, for an error.

        Args:
            ctx: what `self` is, or None

        Returns:
            the function, or the method laid out in it
        """
        name:str = "" if (self._function is None) else self._function.name

        if (ctx is not None):
            name = f"{ctx.method}, in {name}"

        return name

    def _expr(
        self,
        node:ASTNode,
        ctx:_Context|None,
        pre:list[ASTNode],
    ) -> ASTNode:
        """
        Lay out the method calls in an expression, and write the names of a
        method's own as what they stand for.

        Args:
            node: the expression
            ctx: what `self` is, in a method's body, else None
            pre: the statements an expression's calls need first, which
                 this adds to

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
                node.base = self._expr(node.base, ctx, pre)
                node.index = self._expr(node.index, ctx, pre)
            case ASTMember():
                node.base = self._expr(node.base, ctx, pre)
            case ASTUnaryOperation():
                node.operand = self._expr(node.operand, ctx, pre)
            case ASTBinaryOperation():
                node.left = self._expr(node.left, ctx, pre)
                node.right = self._expr(node.right, ctx, pre)
            case ASTList():
                node.elements = [
                    self._expr(each, ctx, pre) for each in node.elements
                ]
            case ASTFunctionCall():
                found:ASTNode|None = self._call(node, ctx, pre, True)

                if (found is None):
                    raise ValueError(
                        f"{self._where(ctx)}: {node.name} gives nothing " +
                        "back, so it is no value"
                    )

                ret = found
            case _:
                pass

        return ret

    def _named(self, node:ASTReference, ctx:_Context|None) -> ASTNode:
        """
        Write a name in a method's body as what it stands for: a field of
        `self` as the field of the instance, and a parameter or local as
        its own name here.

        Args:
            node: the name
            ctx: what `self` is, or None

        Returns:
            the name, or what it stands for

        Raises:
            ValueError: when `self` is used by itself
        """
        ret:ASTNode = node

        if (ctx is not None):
            head, _, rest = node.name.partition(SEPARATOR)

            if ((head == SELF_NAME) and (ctx.place is None)):
                raise ValueError(
                    f"{self._where(ctx)}: a static function has no " +
                    f"{SELF_NAME}"
                )

            if (head == SELF_NAME):
                if (rest == ""):
                    raise ValueError(
                        f"{self._where(ctx)}: {SELF_NAME} is only used as " +
                        f"{SELF_NAME}.field or {SELF_NAME}.method(...), as " +
                        "a method is laid out where it is called and the " +
                        "instance is not a value"
                    )

                first, _, tail = rest.partition(SEPARATOR)
                written:str = self.h.field_name(
                    ctx.concrete,
                    ctx.definer,
                    first,
                )

                if (tail != ""):
                    written = f"{written}{SEPARATOR}{tail}"

                ret = _field_of(copy.deepcopy(ctx.place), written)
            elif (head in ctx.renames):
                ret = copy.deepcopy(ctx.renames[head])

                if (rest != ""):
                    raise ValueError(
                        f"{self._where(ctx)}: {head} has no fields written " +
                        "like that"
                    )

        return ret

    def _call(
        self,
        node:ASTFunctionCall,
        ctx:_Context|None,
        pre:list[ASTNode],
        wanted:bool,
    ) -> ASTNode|None:
        """
        Lay out a call if it is of a method, or lay out the calls in its
        arguments.

        Args:
            node: the call
            ctx: what `self` is, or None
            pre: the statements it needs first, which this adds to
            wanted: whether its value is used

        Returns:
            what stands for the call: for a method, its value, or None when
            it gives none (nothing is then left to run); else the call

        Raises:
            ValueError: as `expand` says
        """
        target:tuple[ASTNode, str, str, str|None, str]|None = self._target(
            node,
            ctx,
            pre,
        )

        if (target is None):
            lone:tuple[str, ASTFunctionDef]|None = self._lone_static(node)

            if (lone is not None):
                given:list[ASTNode] = [
                    self._expr(argument, ctx, pre)
                    for argument in node.arguments
                ]
                made_static:ASTNode|None = self._laid_out(
                    None,
                    lone[0],
                    lone[0],
                    lone[1],
                    given,
                    pre,
                    True,
                )

                return made_static if (wanted) else None

            if (node.name != REFERENCE_WORD):
                self._refuse_unknown(node, ctx)

            node.arguments = [
                self._expr(argument, ctx, pre) for argument in node.arguments
            ]

            return node

        place, concrete, name, after, call_name = target
        found:tuple[str, ASTFunctionDef, bool]|None = self.h.find(
            concrete,
            name,
            after,
        )

        if (found is None):
            self._refuse_missing(concrete, name, after, call_name)

        definer, function, static = found
        arguments:list[ASTNode] = [
            self._expr(argument, ctx, pre) for argument in node.arguments
        ]

        ret:ASTNode|None = self._laid_out(
            place,
            concrete,
            definer,
            function,
            arguments,
            pre,
            static,
        )

        # A call that is a statement throws away what a method gives.
        if (not wanted):
            ret = None

        return ret

    def _target(
        self,
        node:ASTFunctionCall,
        ctx:_Context|None,
        pre:list[ASTNode],
    ) -> tuple[ASTNode, str, str, str|None, str]|None:
        """
        Say whether a call is of a method, and of which instance and type.

        Args:
            node: the call
            ctx: what `self` is, or None
            pre: the statements the instance's index needs first

        Returns:
            what it is called on (a node), the actual type, the method's
            name, the class to look after (for `Super`), and the call's
            name as written; or None when it is no method's

        Raises:
            ValueError: when it is a method's but is not written right
        """
        ret:tuple[ASTNode, str, str, str|None, str]|None = None
        receiver:ASTNode|None = node.annotations.get(RECEIVER)

        if (receiver is not None):
            root:ASTNode = receiver

            while (isinstance(root, (ASTSubscript, ASTMember))):
                root = root.base

            if (
                (isinstance(root, ASTReference)) and
                (root.name in self.arrays) and
                (isinstance(receiver, ASTSubscript))
            ):
                place:ASTNode = self._expr(
                    copy.deepcopy(receiver),
                    ctx,
                    pre,
                )
                _check_repeatable(place, self._where(ctx))
                ret = (place, self.arrays[root.name], node.name, None, node.name)
            else:
                raise ValueError(
                    f"{self._where(ctx)}: the type of what {node.name} is " +
                    "called on is not known here: only an element of an " +
                    "array of classes in the map is " + PYTHON_NOTE
                )
        elif (SEPARATOR in node.name):
            owner, _, name = node.name.rpartition(SEPARATOR)

            if (owner == SUPER_NAME):
                ret = self._super(node, ctx, name)
            elif ((ctx is not None) and (owner == SELF_NAME)):
                ret = (ctx.place, ctx.concrete, name, None, node.name)
            elif (owner in self.instances):
                ret = (
                    ASTReference(owner),
                    self.instances[owner],
                    name,
                    None,
                    node.name,
                )

        return ret

    def _super(
        self,
        node:ASTFunctionCall,
        ctx:_Context|None,
        name:str,
    ) -> tuple[ASTNode, str, str, str|None, str]:
        """
        Read `Super.foo(self, ...)`: the next class's foo, in the order of
        the actual type.

        Args:
            node: the call
            ctx: what `self` is
            name: the method

        Returns:
            as `_target` does, with the class to look after

        Raises:
            ValueError: when it is not in a method, or is not given self
        """
        if (ctx is None):
            raise ValueError(
                f"{self._where(ctx)}: {SUPER_NAME} is of a method, and is " +
                "written in one"
            )

        first:ASTNode|None = node.arguments[0] if (node.arguments) else None

        if (
            (not isinstance(first, ASTReference)) or
            (first.name != SELF_NAME)
        ):
            raise ValueError(
                f"{self._where(ctx)}: {SUPER_NAME}.{name} is given {SELF_NAME} " +
                f"first, as {SUPER_NAME}.{name}({SELF_NAME}, ...)"
            )

        node.arguments = node.arguments[1:]

        return (ctx.place, ctx.concrete, name, ctx.definer, node.name)

    def _refuse_unknown(
        self,
        node:ASTFunctionCall,
        ctx:_Context|None,
    ) -> None:
        """
        Refuse a call of a method of what is passed in, whose type is not
        known here.

        Args:
            node: the call
            ctx: what `self` is

        Raises:
            ValueError: when it is one
        """
        function:ASTFunctionDef|None = self._function

        if ((ctx is not None) or (function is None)):
            return

        head:str = node.name.partition(SEPARATOR)[0]

        for parameter in function.parameters:
            if ((parameter.name == head) and (SEPARATOR in node.name)):
                written:str = (parameter.type or "").lstrip("&")
                full:str = written

                if (SEPARATOR not in written):
                    full = _joined(self._module, written)

                if (full in self.h.by_name):
                    raise ValueError(
                        f"{function.name}: the type of {head} is not " +
                        f"known here, so which {node.name.partition('.')[2]} " +
                        f"runs cannot be told: {head} is passed in as a " +
                        f"{written}, which may be any of its children. " +
                        "Call it on an instance in the map " + PYTHON_NOTE
                    )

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
        struct:ASTStruct = self.h.by_name[concrete]

        if (not isinstance(struct, ASTClass)):
            raise ValueError(
                f"{written}: {concrete} is a struct, and a struct has no " +
                "methods: make it a class"
            )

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

    def _laid_out(
        self,
        place:ASTNode|None,
        concrete:str,
        definer:str,
        function:ASTFunctionDef,
        arguments:list[ASTNode],
        pre:list[ASTNode],
        static:bool=False,
    ) -> ASTNode|None:
        """
        Make a method's body for one call.

        Args:
            place: what it is called on
            concrete: the actual type
            definer: the class the method is written in
            function: the method
            arguments: what it is given, after the instance
            pre: where its statements go, before the one it is called from
            static: whether it is a static function, with no instance

        Returns:
            its value, or None when it gives none

        Raises:
            ValueError: when it cannot be laid out
        """
        full:str = f"{definer}{SEPARATOR}{function.name}"
        parameters:list = function.parameters if (static) else (
            function.parameters[1:]
        )

        if (full in self._within):
            raise ValueError(
                f"{full} calls itself, through " +
                " -> ".join([*self._within, full]) +
                ": a method is laid out where it is called, so it cannot"
            )

        if (len(self._within) >= DEEPEST_METHOD):
            raise ValueError(
                f"{full}: methods are called more than {DEEPEST_METHOD} deep"
            )

        if (len(arguments) != len(parameters)):
            raise ValueError(
                f"{full} takes {len(parameters)} and is given " +
                f"{len(arguments)}"
            )

        body:list[ASTNode] = copy.deepcopy(function.body)
        _check_body(full, body)
        renames:dict[str, ASTNode] = {}
        written:set[str] = _assigned(body)

        for parameter, argument in zip(parameters, arguments):
            if (isinstance(argument, ASTNumber)):
                renames[parameter.name] = argument
            elif (parameter.type is not None):
                kept:str = self._fresh(parameter.name)
                pre.append(ASTAssignment(
                    ASTReference(kept),
                    argument,
                    parameter.type,
                ))
                renames[parameter.name] = ASTReference(kept)
            elif (
                (isinstance(argument, ASTReference)) and
                (parameter.name not in written)
            ):
                renames[parameter.name] = argument
            else:
                raise ValueError(
                    f"{full}: {parameter.name} is given more than a name or " +
                    "a number, or is written to: write its type, as " +
                    f"{parameter.name}:U8, so that it is kept in a local"
                )

        for node in statements_in(body):
            if (
                (isinstance(node, ASTAssignment)) and
                (node.type is not None) and
                (isinstance(node.target, ASTReference)) and
                (node.target.name not in renames)
            ):
                renames[node.target.name] = ASTReference(
                    self._fresh(node.target.name)
                )

        final:ASTNode|None = None

        if ((len(body) > 0) and (isinstance(body[-1], ASTReturn))):
            final = body.pop().value

        inner:_Context = _Context(place, concrete, definer, renames, full)
        self._within.append(full)

        try:
            pre.extend(self._block(body, inner))
            ret:ASTNode|None = None

            if (final is not None):
                ret = self._expr(final, inner, pre)
        finally:
            self._within.pop()

        return ret

    def _lone_static(
        self,
        node:ASTFunctionCall,
    ) -> tuple[str, ASTFunctionDef]|None:
        """
        Find the static function a call names by its type, `Tally.twice`.

        Args:
            node: the call

        Returns:
            the class's full name and the function, or None when the call
            is of no static function
        """
        ret:tuple[str, ASTFunctionDef]|None = None
        prefix, _, name = node.name.rpartition(SEPARATOR)

        if (prefix != ""):
            for full in (prefix, _joined(self._module, prefix)):
                struct:ASTStruct|None = self.h.by_name.get(full)

                if ((ret is None) and (isinstance(struct, ASTClass))):
                    found = self.h.find(full, name)

                    if ((found is not None) and (found[2])):
                        ret = (found[0], found[1])

        return ret

    def _fresh(self, name:str) -> str:
        """
        Make a name for a local of a method's body that no other has.

        Args:
            name: the parameter's or local's own name

        Returns:
            a name with the number of this expansion in it
        """
        self._count += 1

        return f"{name}_{self._count}"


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


def _field_of(place:ASTNode, written:str) -> ASTNode:
    """
    Write a field, or a field of a field, of an instance.

    Args:
        place: the instance: a name, or an element of an array
        written: the field's name, with dots between the fields

    Returns:
        the field, as one name or as members
    """
    ret:ASTNode = place

    if (isinstance(place, ASTReference)):
        ret = ASTReference(f"{place.name}{SEPARATOR}{written}")
    else:
        for part in written.split(SEPARATOR):
            ret = ASTMember(ret, part)

    return ret


def _check_repeatable(node:ASTNode, where:str) -> None:
    """
    Refuse an element of an array whose index is not a plain expression, as
    each use of the instance in a body works it out again.

    Args:
        node: the element
        where: for an error

    Raises:
        ValueError: when its index has a call or an element in it
    """
    base:ASTNode = node

    while (isinstance(base, (ASTSubscript, ASTMember))):
        if (isinstance(base, ASTSubscript)):
            for part in _nodes(base.index):
                if (isinstance(part, (ASTFunctionCall, ASTSubscript))):
                    raise ValueError(
                        f"{where}: the index of what a method is called on " +
                        "is worked out at each use of self in the method: " +
                        "write it in a local first"
                    )

        base = base.base


def _nodes(node:ASTNode) -> list[ASTNode]:
    """
    List every node in an expression, itself first.

    Args:
        node: the expression

    Returns:
        the nodes
    """
    ret:list[ASTNode] = [node]

    for attribute in type(node).MEANING:
        value:object = getattr(node, attribute)

        if (isinstance(value, ASTNode)):
            ret.extend(_nodes(value))
        elif (isinstance(value, list)):
            for item in value:
                if (isinstance(item, ASTNode)):
                    ret.extend(_nodes(item))

    return ret


def _check_body(name:str, body:list[ASTNode]) -> None:
    """
    Refuse a method's body that cannot be laid out: one that returns before
    its last statement, or has a label or a jump.

    Args:
        name: the method, for an error
        body: its statements

    Raises:
        ValueError: when it is one
    """
    for node in statements_in(body):
        if (isinstance(node, (ASTLabel, ASTGoto))):
            raise ValueError(
                f"{name} has a label or a goto, which cannot be laid out " +
                "twice in one function"
            )

    last:ASTNode|None = body[-1] if (body) else None

    for node in statements_in(body):
        if ((isinstance(node, ASTReturn)) and (node is not last)):
            raise ValueError(
                f"{name} returns before its last statement: a method is laid " +
                "out where it is called, so it may return only at its end"
            )


def _assigned(body:list[ASTNode]) -> set[str]:
    """
    List the names a body assigns to.

    Args:
        body: its statements

    Returns:
        the names
    """
    ret:set[str] = set()

    for node in statements_in(body):
        if (isinstance(node, ASTAssignment)):
            ret.add(node.target.name)

    return ret
