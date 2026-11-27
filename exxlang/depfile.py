"""Render the files read by one EXX translation as GNU Make rules."""

import re


def _make_path(path, *, target=False):
    spelling = path.as_posix()
    if any(char in spelling for char in "\r\n;|=") or spelling.endswith("\\"):
        raise ValueError(f"cannot represent {spelling!r} in a Make dependency rule")
    special = r"[ \t#:\[\]*?%]" if target else r"[ \t#:\[\]*?]"
    # Backslashes immediately before a quoted character must also be escaped.
    spelling = re.sub(r"(\\*)(" + special + r")", lambda match: match[1] * 2 + "\\" + match[2], spelling)
    return spelling.replace("$", "$$")


def make_dependencies(output, source, abi_files):
    prerequisites = " ".join(_make_path(path) for path in (source, *abi_files))
    rule = f"{_make_path(output, target=True)}: {prerequisites}\n"
    # Empty rules let Make retry translation if a previously imported file was removed.
    return rule + "".join(f"{_make_path(path, target=True)}:\n" for path in abi_files)
