"""
Modules: what each file imports, and every name in it written in full.

A file is a module named by its path under a source root. A name of another
module is reached only through an import, and once every module is read, each
reference is written as its full name, so that nothing after this needs to know
about imports. See docs/reference/language/constants-modules.md, "Modules and
imports".
"""

from collections.abc import (
    Callable,
    Collection,
    Mapping,
)
from typing import Any

from glorp.diagnostic import (
    Diagnostic,
    Level,
)
from glorp.names import NAMESPACE_MARK
from glorp.lexparse.ast import (
    AST,
    ASTAssignment,
    ASTConstant,
    ASTVariable,
    ASTFunctionCall,
    ENV_ROOT,
    ASTFunctionDef,
    ASTImport,
    ASTLabel,
    ASTLabelReference,
    ASTNode,
    ASTReference,
    ASTClass,
    SUPER_NAME,
    expression_nodes,
    expressions_of,
    is_struct_type,
    pointer_to,
    POINTER_TYPE,
    REFERENCE_MARK,
    statements_in,
)

SEPARATOR:str = "."
"""
What joins the parts of a module's name.
"""


def absolute(module:str, imported:ASTImport) -> str:
    """
    Work out the full name of the module an import names.

    Args:
        module: the importing module
        imported: the import

    Returns:
        the module it names, from the top of the source root

    Raises:
        ValueError: when a relative import goes above the source root
    """
    ret:str = imported.module

    if (imported.level > 0):
        parts:list[str] = module.split(SEPARATOR)

        # The module's own name is the last part: its folder is the rest.
        if (imported.level > len(parts)):
            raise ValueError(
                f"{module}: {'.' * imported.level}{imported.module} goes " +
                "above its source root"
            )

        base:list[str] = parts[:len(parts) - imported.level]

        if (imported.module != ""):
            base.append(imported.module)

        ret = SEPARATOR.join(base)

    return ret


def wanted(module:str, tree:AST) -> list[str]:
    """
    List the modules an import may name, for the loader to look for.

    A name taken from a module may itself be a module, so both are listed.

    Args:
        module: the importing module
        tree: its text, read

    Returns:
        the full name of each module it may need, in order
    """
    ret:list[str] = []

    for imported in tree.imports:
        named:str = absolute(module, imported)

        if (named != ""):
            ret.append(named)

        for name, _ in imported.names or []:
            ret.append(_joined(named, name))

    return ret


def imports_for(
    function:ASTFunctionDef,
    namespaces:Collection[str],
) -> list[ASTImport]:
    """
    Write the imports a function written with full names needs, as one
    that was decoded is.

    Args:
        function: the function
        namespaces: the map's namespaces, as source writes them

    Returns:
        an import of each namespace it names, in order of name
    """
    used:set[str] = set()

    def note(name:str) -> str:
        """
        Note the namespace a name is in, and leave it as it is.

        Args:
            name: the name

        Returns:
            it
        """
        best:str = ""

        for namespace in namespaces:
            if (
                (name.startswith(namespace + SEPARATOR)) and
                (len(namespace) > len(best))
            ):
                best = namespace

        if (best != ""):
            used.add(best)

        return name

    _walk(function, set(), note)
    ret:list[ASTImport] = []

    for namespace in sorted(used):
        ret.append(ASTImport(namespace))

    return ret


def resolve(
    trees:Mapping[str, AST],
    namespaces:Collection[str],
    reserved:Collection[str]=(),
    instances:Collection[str]=(),
    map_names:Collection[str]=(),
    annotated:Collection[str]=(),
) -> list[Diagnostic]:
    """
    Write every reference in every module as its full name.

    Args:
        trees: each module's text, read, by its full name
        namespaces: the map's namespaces, as source writes them
        reserved: the language's own words, which a module may not take
        instances: the map's variables that are instances of a struct and
                   have no namespace, as `pulse1` in `pulse1.duty`
        map_names: the names the map gives with no namespace, which a
                   label may hide
        annotated: the modules made of the map's classes, each of which is
                   its namespace's and may share the name

    Returns:
        from "all", a warning of each import nothing uses

    Raises:
        ValueError: when a module and a namespace share a name, an import
                    names what is not there, or a name of another module is
                    used without one
    """
    for module in trees:
        if ((module in namespaces) and (module not in annotated)):
            raise ValueError(
                f"{module} is a module and a namespace of the map: rename " +
                "the file or the namespace"
            )

    places:set[str] = set(trees) | set(namespaces)
    ret:list[Diagnostic] = []
    stored:set[str] = set()

    for module, tree in trees.items():
        for variable in tree.variables:
            stored.add(_joined(module, variable.name))

    for module, tree in trees.items():
        bindings:_Bindings = _Bindings(
            module,
            tree,
            trees,
            places,
            frozenset(reserved),
            frozenset(instances),
            frozenset(map_names),
            frozenset(stored),
            frozenset(annotated),
        )

        for constant in tree.constants:
            bindings.rewrite_constant(constant)

        for variable in tree.variables:
            bindings.rewrite_variable(variable)

        for struct in tree.structs:
            bindings.rewrite_struct(struct)

        for function in tree.body:
            ret.extend(bindings.shadowed(function))
            bindings.rewrite(function)

        for name in bindings.unused():
            ret.append(Diagnostic(
                f"{module}: {name} is imported, and nothing uses it",
                Level.ALL,
            ))

    return ret


class _Bindings:
    """
    What each name used in one module stands for.
    """

    def __init__(
        self,
        module:str,
        tree:AST,
        trees:Mapping[str, AST],
        places:set[str],
        reserved:frozenset[str],
        instances:frozenset[str]=frozenset(),
        map_names:frozenset[str]=frozenset(),
        stored:frozenset[str]=frozenset(),
        annotated:frozenset[str]=frozenset(),
    ) -> None:
        """
        Work out a module's names, from its constants, functions and imports.

        Args:
            module: the module
            tree: its text, read
            trees: every module's
            places: every module and namespace of the map
            reserved: the language's own words, which it may not take
            instances: the map's instances of structs with no namespace
            map_names: the names the map gives with no namespace

        Raises:
            ValueError: when an import names what is not there, or two
                        things take one name
        """
        self._module:str = module
        self._reserved:frozenset[str] = reserved
        self._instances:frozenset[str] = instances
        self._map_names:frozenset[str] = map_names
        self._stored:frozenset[str] = stored
        self._annotated:frozenset[str] = annotated
        self._names:dict[str, str] = {}
        self._modules:set[str] = set()
        self._imported:list[str] = []
        self._used:set[str] = set()

        for named in [
            *tree.constants, *tree.variables, *tree.body, *tree.structs,
        ]:
            self._bind(named.name, _joined(module, named.name))

        for imported in tree.imports:
            self._take(imported, trees, places)

    def rewrite(self, function:ASTFunctionDef) -> None:
        """
        Write each reference in a function as its full name.

        Args:
            function: the function, changed where it stands

        Raises:
            ValueError: when it names another module's name that is not
                        imported
        """
        own:set[str] = {ENV_ROOT}

        for parameter in function.parameters:
            own.add(parameter.name)

            # A struct that is taken is written in full, as a field of
            # another module's is.
            if (parameter.type is not None):
                parameter.type = self._type_in_full(parameter.type)

        if (function.result is not None):
            function.result = self._type_in_full(function.result)

        for node in statements_in(function.body):
            if (
                (isinstance(node, ASTAssignment)) and
                (node.type is not None)
            ):
                node.type = self._type_in_full(node.type)

            for root in expressions_of(node):
                for part in expression_nodes(root):
                    if (
                        (isinstance(part, ASTFunctionCall)) and
                        (part.type is not None) and
                        (is_struct_type(part.type))
                    ):
                        part.type = self._full(part.type)

        _walk(function, own, self._full)

    def _type_in_full(self, type_:str) -> str:
        """
        Write the struct a type names in full: a struct taken by reference,
        or pointed at.

        Args:
            type_: the type as written

        Returns:
            it, with the struct's name in full
        """
        ret:str = type_
        mark:str = REFERENCE_MARK if (type_.startswith(REFERENCE_MARK)) else ""
        held:str = type_.removeprefix(REFERENCE_MARK)
        pointee:str|None = pointer_to(held)

        if (pointee is not None):
            ret = f"{mark}{POINTER_TYPE}[{self._type_in_full(pointee)}]"
        elif (is_struct_type(held)):
            ret = mark + self._full(held)

        return ret

    def shadowed(self, function:ASTFunctionDef) -> list[Diagnostic]:
        """
        Warn of each label of a function that has a name of something else
        in the module or the function, which the label then hides.

        Args:
            function: the function

        Returns:
            a warning for each
        """
        ret:list[Diagnostic] = []
        taken:dict[str, str] = {}

        for name in self._map_names:
            taken[name] = "a name in the map"

        for name, full in self._names.items():
            taken[name] = full

        for parameter in function.parameters:
            taken[parameter.name] = "a parameter"

        for name in _declared(function, _local_of):
            taken[name] = "a local"

        for label in _declared(function, _label_of):
            if (label in taken):
                ret.append(Diagnostic(
                    f"{self._module}: {function.name}: the label {label} " +
                    f"hides {taken[label]}",
                    Level.ALWAYS,
                ))

        return ret

    def rewrite_variable(self, variable:ASTVariable) -> None:
        """
        Write the struct a variable's type names in full, and each name its
        start value is worked out of.

        Args:
            variable: the variable, changed where it stands

        Raises:
            ValueError: when it names another module's name that is not
                        imported
        """
        if (variable.value is not None):
            _walk(variable.value, {ENV_ROOT}, self._full)

        element:str = variable.type
        lengths:str = ""

        if ("[" in element):
            element, mark, rest = element.partition("[")
            lengths = mark + rest

        if ((element != POINTER_TYPE) and (is_struct_type(element))):
            full:str = self._full(element)
            module, _, short = full.rpartition(SEPARATOR)
            element = f"{module}{NAMESPACE_MARK}{short}"

        variable.type = element + lengths

    def rewrite_struct(self, struct:ASTClass) -> None:
        """
        Write each name a struct's sizes and values are worked out of as its
        full name.

        Args:
            struct: the struct, changed where it stands

        Raises:
            ValueError: when it names another module's name that is not
                        imported
        """
        # A method has its own names, which `self` is the first of.
        _walk(
            [struct.size, struct.fields, struct.statics],
            {ENV_ROOT},
            self._full,
        )

        for function in [*struct.methods, *struct.static_functions]:
            self.rewrite(function)

        struct.bases = [self._qualified(base) for base in struct.bases]
        struct.parent = struct.bases[0] if (struct.bases) else None

        # A field of a struct of another module is written in full; one of
        # this module's own stays as it is, as the module lays them out.
        for field in struct.fields:
            if (is_struct_type(field.type)):
                full:str = self._full(field.type)

                if (full.rpartition(SEPARATOR)[0] != self._module):
                    field.type = full

    def _qualified(self, name:str) -> str:
        """
        Write a base's name as another module's in full, and as it is when
        it is this module's own.

        Args:
            name: the name as written

        Returns:
            the name
        """
        full:str = self._full(name)
        ret:str = name

        # A variable is written in full even by its own module, as its
        # address is bound by its full name.
        if (
            (full.rpartition(SEPARATOR)[0] != self._module) or
            (any(
                (full == stored) or (full.startswith(stored + SEPARATOR))
                for stored in self._stored
            ))
        ):
            ret = full

        return ret

    def rewrite_constant(self, constant:ASTConstant) -> None:
        """
        Write each name a constant is worked out of as its full name.

        Args:
            constant: the constant, changed where it stands

        Raises:
            ValueError: when it names another module's name that is not
                        imported
        """
        _walk(constant.value, {ENV_ROOT}, self._full)

    def unused(self) -> list[str]:
        """
        List what the module imports and nothing in it uses.

        Returns:
            each name an import binds, as written, that nothing used
        """
        ret:list[str] = [
            name for name in self._imported if (name not in self._used)
        ]

        return ret

    def _full(self, name:str) -> str:
        """
        Work out the full name a reference stands for.

        Args:
            name: the reference as written

        Returns:
            its full name, or the name as it is where nothing here binds it

        Raises:
            ValueError: when its first part is not bound and it has more
        """
        parts:list[str] = name.split(SEPARATOR)
        head:str = parts[0]
        rest:list[str] = parts[1:]
        ret:str = name

        if (head == SUPER_NAME):
            ret = name
        elif (head in self._names):
            self._used.add(head)
            ret = SEPARATOR.join([self._names[head]] + rest)
        elif (self._imported_whole(name)):
            ret = name
        elif (head in self._instances):
            ret = name
        elif (len(rest) > 0):
            raise ValueError(
                f"{self._module}: {name} names {head}, which is not " +
                f"imported: write import {head}, or from ... import {head}"
            )

        return ret

    def _imported_whole(self, name:str) -> bool:
        """
        Say whether a name is in a module imported by its full name.

        Args:
            name: the reference

        Returns:
            True when one is the start of it
        """
        ret:bool = False

        for module in self._modules:
            if (name.startswith(module + SEPARATOR)):
                self._used.add(module)
                ret = True

        return ret

    def _take(
        self,
        imported:ASTImport,
        trees:Mapping[str, AST],
        places:set[str],
    ) -> None:
        """
        Bind what one import names.

        Args:
            imported: the import
            trees: every module's text, read
            places: every module and namespace of the map

        Raises:
            ValueError: when it names what is not there
        """
        named:str = absolute(self._module, imported)
        is_package:bool = _is_package(named, places)

        if (imported.names is None):
            if (named not in places):
                raise ValueError(f"{self._module}: there is no module {named}")

            if (imported.alias is None):
                self._modules.add(named)
                self._imported.append(named)
            else:
                self._bind(imported.alias, named)
                self._imported.append(imported.alias)
        else:
            if ((named not in places) and (not is_package)):
                raise ValueError(f"{self._module}: there is no module {named}")

            for name, alias in imported.names:
                full:str = _joined(named, name)
                bound:str = name

                if (alias is not None):
                    bound = alias

                if (
                    (full not in places) and
                    (named not in self._annotated) and
                    (not _has_name(trees, named, name, places))
                ):
                    raise ValueError(
                        f"{self._module}: {named} has no {name} to import"
                    )

                self._bind(bound, full)
                self._imported.append(bound)

    def _bind(self, name:str, full:str) -> None:
        """
        Say what a name stands for.

        Args:
            name: the name as written in the module
            full: its full name

        Raises:
            ValueError: when it stands for something else already, or is one
                        of the language's own words
        """
        if (name in self._reserved):
            raise ValueError(
                f"{self._module}: {name} is one of the language's own " +
                f"words, so {full} cannot be called it: import it as " +
                "another name"
            )

        if ((name in self._names) and (self._names[name] != full)):
            raise ValueError(
                f"{self._module}: {name} is {self._names[name]} and {full}"
            )

        self._names[name] = full


def _walk(node:Any, own:set[str], full:Any) -> None:
    """
    Write each reference under a node as its full name, where it stands.

    Args:
        node: a node, or a list or tuple of them
        own: the function's own names, which are not rewritten; a local
             is added as it is assigned with its type
        full: gives a name's full name
    """
    if (isinstance(node, (list, tuple))):
        for item in node:
            _walk(item, own, full)
    elif (isinstance(node, ASTNode)):
        # A local is the function's from where it is first assigned.
        if ((isinstance(node, ASTAssignment)) and (node.type is not None)):
            own.add(node.target.name)

        if (
            (isinstance(node, ASTReference)) and
            (not isinstance(node, ASTLabelReference)) and
            (node.name.split(SEPARATOR)[0] not in own)
        ):
            node.name = full(node.name)

        for attribute in type(node).MEANING:
            _walk(getattr(node, attribute), own, full)


def _declared(node:Any, found:Callable[[ASTNode], str|None]) -> list[str]:
    """
    List the names a node's tree declares, in the order they come.

    Args:
        node: a node, or a list or tuple of them
        found: gives the name a node declares, or None where it declares
               none

    Returns:
        each name
    """
    ret:list[str] = []

    if (isinstance(node, (list, tuple))):
        for item in node:
            ret.extend(_declared(item, found))
    elif (isinstance(node, ASTNode)):
        name:str|None = found(node)

        if (name is not None):
            ret.append(name)

        for attribute in type(node).MEANING:
            ret.extend(_declared(getattr(node, attribute), found))

    return ret


def _label_of(node:ASTNode) -> str|None:
    """
    Name the label a node declares.

    Args:
        node: the node

    Returns:
        its name, or None when it is no label
    """
    ret:str|None = None

    if (isinstance(node, ASTLabel)):
        ret = node.name

    return ret


def _local_of(node:ASTNode) -> str|None:
    """
    Name the local a node declares, as `name:type = value`.

    Args:
        node: the node

    Returns:
        its name, or None when it declares none
    """
    ret:str|None = None

    if ((isinstance(node, ASTAssignment)) and (node.type is not None)):
        ret = node.target.name

    return ret


def _joined(module:str, name:str) -> str:
    """
    Write a name in a module in full.

    Args:
        module: the module, or empty for none
        name: the name

    Returns:
        the two with a dot, or the name alone
    """
    ret:str = name

    if (module != ""):
        ret = f"{module}{SEPARATOR}{name}"

    return ret


def _is_package(named:str, places:set[str]) -> bool:
    """
    Say whether a name is a folder of modules.

    Args:
        named: the name
        places: every module and namespace of the map

    Returns:
        True when some module is under it
    """
    ret:bool = False

    for place in places:
        if ((named == "") or (place.startswith(named + SEPARATOR))):
            ret = True

    return ret


def _has_name(
    trees:Mapping[str, AST],
    module:str,
    name:str,
    places:set[str],
) -> bool:
    """
    Say whether a module or namespace of the map has a name to import.

    What a namespace of the map holds is checked where the name is used, as
    sites name places in it too.

    Args:
        trees: every module's text, read
        module: the module or namespace
        name: the name
        places: every module and namespace of the map

    Returns:
        True when it may be there
    """
    ret:bool = ((module in places) and (module not in trees))

    if (module in trees):
        for named in [
            *trees[module].constants,
            *trees[module].variables,
            *trees[module].body,
            *trees[module].structs,
        ]:
            if (named.name == name):
                ret = True

    return ret
