"""
Lowering to the 65816, the back end's compiling half. Not built yet.
"""

from collections.abc import Mapping

from glorp.address import Address
from glorp.isa.w65816.state import State
from glorp.lexparse.ast import ASTFunctionDef
from glorp.portable.checker import Checked


class Compiler:
    """
    Will lower one checked body.
    """

    def __init__(
        self,
        checked:Checked,
        isa:str,
        known:Mapping[Address, State],
    ) -> None:
        """
        Take what there is to lower.

        Args:
            checked: the body
            isa: the isa of what comes out
            known: the state on entry to what it may call
        """
        self._checked:Checked = checked

    def lower(self) -> ASTFunctionDef:
        """
        Refuse, as it is not built.

        Returns:
            nothing yet

        Raises:
            NotImplementedError: always, for now
        """
        raise NotImplementedError(
            f"{self._checked.name}: lowering to the 65816 is not built"
        )
