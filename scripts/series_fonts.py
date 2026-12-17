"""Inspect only the exact approved font file, including its collection faces."""

NOTO_SC_FAMILIES = frozenset({"Noto Sans SC", "Noto Sans CJK SC"})


def load_face(path, size, index):
    from PIL import ImageFont

    # truetype() may substitute an installed file with the same basename on error.
    return ImageFont.FreeTypeFont(str(path), size=size, index=index)


def matching_faces(path, families):
    # Collections may start with JP and KR before SC. FreeType rejects an
    # out-of-range index; bound the scan even for unrecognized collections.
    for index in range(64):
        try:
            font = load_face(path, 16, index)
        except OSError:
            return
        if font.getname()[0] in families:
            yield index, font


def apply_weight(font, weight):
    """Use the requested variable weight, or the intentional static Bold option."""
    try:
        axes = font.get_variation_axes() or []
    except (AttributeError, OSError):
        axes = []
    values = []
    has_weight = False
    for axis in axes:
        label = axis.get("name")
        if isinstance(label, bytes):
            label = label.decode("utf-8", errors="replace")
        if str(label or "").strip().casefold() in ("weight", "wght"):
            if not axis["minimum"] <= weight <= axis["maximum"]:
                raise ValueError(f"variable font must support weight {weight}")
            values.append(weight)
            has_weight = True
        else:
            values.append(axis["default"])
    if has_weight:
        try:
            font.set_variation_by_axes(values)
        except (AttributeError, OSError, ValueError) as exc:
            raise ValueError(f"could not set variable font to weight {weight}") from exc
    elif font.getname()[1].strip().casefold() != "bold":
        raise ValueError("the static Noto Sans font face must be Bold")
