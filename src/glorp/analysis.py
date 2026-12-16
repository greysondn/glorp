"""
A build run from Python: a project read once, and built many times.

This is the way in for another program, such as one that builds a stage at
a time. The project may be files on disk or text held in memory, the files
of the game are bytes, and what comes back is runs of bytes for each file,
never a folder. What is learned of the originals (what jumps where, and
what the coverage gate says) is kept, so that each build only checks what
its own values change.
"""

import pathlib
from collections.abc import (
    Iterable,
    Mapping,
)
from typing import Optional

from glorp import (
    image,
    patcher,
    project,
)
from glorp.cli import (
    MACHINES,
    PLATFORMS,
)
from glorp.contract import Platform
from glorp.loader import Loader


class Analysis:
    """
    A project read against the files it is for, ready to be built.
    """

    def __init__(
        self,
        path:pathlib.Path,
        files:Iterable[bytes],
        release:Optional[str]=None,
        texts:Optional[Mapping[pathlib.Path, str]]=None,
        warning_levels:Iterable[str]=(),
    ) -> None:
        """
        Read a project.

        Args:
            path: the project's file
            files: the game's files, as they came
            release: the release, or None to tell it from the files
            texts: the project's files held in memory, by path, read in
                   place of the disk, or None
            warning_levels: the levels of warning chosen, as -W gives them

        Raises:
            LookupError: when it names what is not there, or the files are
                         no release of it
            NotImplementedError: when it needs what is not built
            OSError: when a file of the project cannot be read
            ValueError: when it does not hold up
        """
        loader:Loader = Loader(path, texts)
        originals:dict[str, bytes] = {}

        for data in files:
            originals[image.checksum(data)] = data

        if (loader.platform not in PLATFORMS):
            raise NotImplementedError(
                f"The platform {loader.platform!r} is not built. These " +
                "are: " + ", ".join(PLATFORMS)
            )

        platform:Platform = PLATFORMS[loader.platform]()
        chosen:str = project.release_of(loader, set(originals), release)

        self.project:project.Project = project.Project(
            loader,
            platform,
            chosen,
            originals,
            warning_levels,
            MACHINES,
        )
        self._originals:dict[str, bytes] = originals
        self._known:patcher.Known = patcher.Known()

    def build(
        self,
        settings:Optional[Mapping[str, int]]=None,
        chosen:Optional[Iterable[str]]=None,
        given:Optional[Mapping[str, bytes]]=None,
    ) -> dict[str, list[patcher.Run]]:
        """
        Build once from the originals, with values for this build.

        Args:
            settings: values over the project's own settings, or None
            chosen: the patches' names in the order wanted, or None for all
            given: bytes for this build's writes, by name, or None

        Returns:
            what was written into each file, as runs, by the image's name,
            or by the file's key in meta's versions where it is no image

        Raises:
            LookupError: when something needed is not to be had
            NotImplementedError: when it needs what is not built
            ValueError: when a patch cannot be applied, so that none is
        """
        state:patcher.State = patcher.Patcher(
            self.project,
            patcher.State(self._originals),
            settings,
            self._known,
            given,
        ).apply(chosen)
        ret:dict[str, list[patcher.Run]] = {}

        for key, sha1 in self.project.files().items():
            if (sha1 in state.current):
                ret[key] = patcher.runs(state, sha1)

        return ret
