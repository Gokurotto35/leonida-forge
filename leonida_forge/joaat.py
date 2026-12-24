"""Jenkins one-at-a-time hash, as Rockstar uses it for names ("joaat")."""

M32 = 0xFFFFFFFF


def joaat(name: str) -> int:
    """Hash a name exactly as written. The save's keys are case-sensitive:
    "MasterVersion" is $0x029bbf82, "masterversion" is something else."""
    h = 0
    for c in name.encode("utf-8"):
        h = (h + c) & M32
        h = (h + (h << 10)) & M32
        h ^= h >> 6
    h = (h + (h << 3)) & M32
    h ^= h >> 11
    h = (h + (h << 15)) & M32
    return h


def joaat_lower(name: str) -> int:
    """The classic lower-casing joaat the game uses for asset names (models, items)."""
    return joaat(name.lower())


def key_of(h: int) -> str:
    """The JSON key the save uses for a hash, e.g. 0x74b31be3 -> "$0x74b31be3"."""
    return "$0x%08x" % h


def hash_of_key(key: str) -> int | None:
    """The hash inside a "$0x........" key, or None for any other key."""
    if len(key) == 11 and key.startswith("$0x"):
        try:
            return int(key[3:], 16)
        except ValueError:
            return None
    return None
