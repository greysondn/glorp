"""
Tasks for the project, run with invoke.
"""

import platform
from pathlib import Path

from invoke.context import Context
from invoke.tasks import task

TARGET_EXTENSIONS:list[str] = [
    ".py",
]
"""
File extensions the dump task copies.
"""

EXCLUDE_FOLDERS:list[str] = [
    "venv",
]
"""
Folders the dump task skips, matched anywhere in a file's path.
"""

EXCLUDE_FILES:list[str] = [
    "config.yaml",
]
"""
Files the dump task skips, matched anywhere in a file's name.
"""


@task
def build(ctx:Context) -> None:
    """
    Build the project. Nothing to build on any platform yet.

    Args:
        ctx: invoke's context
    """
    match platform.system():
        case _:
            print(f"Running on unimplemented platform: {platform.system()}")


@task
def clean(ctx:Context) -> None:
    """
    Clean the build. Nothing to clean on any platform yet.

    Args:
        ctx: invoke's context
    """
    match platform.system():
        case _:
            print(f"Running on unimplemented platform: {platform.system()}")


def is_dump_skipped(file_path:Path) -> bool:
    """
    Decide whether the dump task leaves a file out.

    Args:
        file_path: the file to decide on

    Returns:
        True when the file is not a file, or is an excluded one
    """
    ret:bool = False

    if (not file_path.is_file()):
        ret = True

    for file in EXCLUDE_FILES:
        if (file in file_path.name):
            ret = True

    for folder in EXCLUDE_FOLDERS:
        if (folder in str(file_path)):
            ret = True

    return ret


@task
def dump(ctx:Context, output:str="code.txt") -> None:
    """
    Dump the source into one file, for pasting somewhere that wants it all.

    Args:
        ctx: invoke's context
        output: the file to write
    """
    root:Path = Path(".")

    with open(output, "w", encoding="utf-8") as outfile:
        for file_path in root.rglob("*"):
            if (file_path.suffix.lower() in TARGET_EXTENSIONS):
                if (not is_dump_skipped(file_path)):
                    outfile.write(f"\n\n===== {file_path} =====\n\n")
                    outfile.write(file_path.read_text(encoding="utf-8"))
                    outfile.write("\n")

    print(f"Done! Dumped to {output}")


@task
def test(
    ctx:Context,
    cov:bool=False,
    timeout:int=60,
    workers:str="auto",
) -> None:
    """
    Run the tests, with pyproject.toml's --isort and --cov switched off.

    The coding standard forbids isort, and coverage's tracer makes the
    slowest tests run several times over, past a short timeout. Coverage
    is off unless asked for. The tests run in parallel, and Python keeps its
    compiled files between runs (they are ignored by git).

    Args:
        ctx: invoke's context
        cov: whether to measure coverage of src, into an html report
        timeout: the most seconds one test may take
        workers: how many processes run tests, "auto" for one a core, or
                 "0" to run them in this one, as for a debugger
    """
    command:str = (
        "python -m pytest -o addopts= -p no:cacheprovider --showlocals -s " +
        f"--timeout={timeout} --timeout-method=thread -n {workers}"
    )

    if (cov):
        command += " --cov=src --cov-report html"

    ctx.run(command)


@task
def prerelease(ctx:Context) -> None:
    """
    Prepare a release. Nothing to prepare on any platform yet.

    Args:
        ctx: invoke's context
    """
    match platform.system():
        case _:
            print(f"Running on unimplemented platform: {platform.system()}")


@task
def release(ctx:Context) -> None:
    """
    Make a release. Nothing to make on any platform yet.

    Args:
        ctx: invoke's context
    """
    match platform.system():
        case _:
            print(f"Running on unimplemented platform: {platform.system()}")
