"""Output-name suggestions and labels shared by the workspaces."""

from archive_engine import ArchiveError


def suggest_value(field, previous, suggestion):
    """Refresh an automatic value while keeping text edited by the user."""
    if field.get() == previous:
        field.set(suggestion)
    return suggestion


def suggested_stem(stem, operation=""):
    tail = f"－{operation}" if operation else ""
    if tail:
        stem = stem.removesuffix(tail)
    # Leave room within a Windows filename for the extension, a collision
    # number and the temporary suffix. Do not split a Unicode surrogate pair.
    size = 2 * (230 - len(tail))
    base = stem.encode("utf-16-le")[:size].decode("utf-16-le", errors="ignore").rstrip(" .")
    return (base or "輸出結果") + tail


def display_filename(name, limit=40):
    if len(name) <= limit:
        return name
    return name[:limit - 13] + "…" + name[-12:]


def filename_hint(formatter, *args, limit=40):
    try:
        name = formatter(*args)
    except ArchiveError:
        return "請輸入有效的檔名"
    return "預計輸出  " + display_filename(name, limit)
