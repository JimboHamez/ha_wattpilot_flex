"""Parse the firmware version names a charger reports.

The charger names its firmware in more than one form. A release reports a plain
``43.5`` as both its installed version (``fwv``) and its offered one (``onv``).
A release candidate does not: firmware 44.0-rc1 reports ``44.0-rc1-4-g065980e095``
as installed and offers itself as ``44.0-rc1-4``. That is ``git describe`` output:
4 commits after the ``44.0-rc1`` tag, then ``-g`` and the abbreviated commit
hash. The hash names the build, not a version, and PEP 440 has no place for it,
so ``packaging`` rejects the whole string. Without the hash both forms parse as
``44.0rc1.post4``, which sorts after ``44.0rc1`` and before ``44.0``, the same
order ``git describe`` implies.
"""

from __future__ import annotations

import re
from typing import Final

from packaging.version import InvalidVersion, Version

# The "-g<hash>" git-describe appends to a build made after a tag.
_GIT_DESCRIBE_HASH: Final = re.compile(r"-g[0-9a-f]{4,}$", re.IGNORECASE)

# The free-form cleanup the update entity used before, kept as a fallback for a
# name PEP 440 rejects outright: it reads "x" as 0 and drops anything after the
# version and its first pre-release tag ("1.x" -> "1.0", "V1.2.3-beta4 final"
# -> "1.2.3beta4").
_FREE_FORM: Final = re.compile(
    r"^(v|ver|vers|version)*\s*\.*\s*([0-9.x]*)\s*-?\s*((alpha|beta|dev|rc|post|a|b|release)+[0-9]*)?\s*.*$"
)


def parse_firmware_version(raw: object) -> Version | None:
    """Parse a firmware version name as the charger reports it.

    Args:
        raw: The version name, e.g. ``"43.5"``, ``"44.0-rc1-4"`` or
            ``"44.0-rc1-4-g065980e095"``.

    Returns:
        The parsed version, or None when ``raw`` is None or not a version.
    """
    if raw is None:
        return None
    name = _GIT_DESCRIBE_HASH.sub("", str(raw).strip())
    try:
        return Version(name)
    except InvalidVersion:
        pass
    try:
        return Version(_FREE_FORM.sub(r"\2\3", name.lower().replace("x", "0")))
    except InvalidVersion:
        return None
