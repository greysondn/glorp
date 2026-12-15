"""
The syntax tree glorp's parser builds.
"""


class ASTNode:
    """
    Base class of every node in the syntax tree.
    """


class ASTNodeWithBody(ASTNode):
    """
    A node that holds a list of other nodes, such as a function.
    """

    def __init__(self) -> None:
        """
        Make a node with an empty body.
        """
        self.body:list[ASTNode] = []
        self.body_indent:int = 0

    def add_node(self, node:ASTNode) -> None:
        """
        Add a node to the end of the body.

        Args:
            node: the node to add
        """
        self.body.append(node)


class AST(ASTNodeWithBody):
    """
    The root of a syntax tree: a body and nothing else.
    """

    def __init__(self) -> None:
        """
        Make an empty tree.
        """
        super().__init__()


class ASTFunctionCall(ASTNode):
    """
    A call to a function.
    """

    def __init__(self) -> None:
        """
        Make a call with no name set yet.
        """
        super().__init__()

        self.name:str = "NAME_NOT_SET"


class ASTFunctionDef(ASTNodeWithBody):
    """
    The definition of a function.
    """

    def __init__(self) -> None:
        """
        Make a definition with no name set yet.
        """
        super().__init__()

        self.name:str = "NAME_NOT_SET"
