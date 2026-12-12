"""Narrow Mandarin spoken-action screen. Meaning still needs an audio-only read."""
import re
import unicodedata


_BARE_STOP = re.compile(
    r"(?:^|[,\n。.!?:;、…—“‘「『(])"
    r"(?:所以|于是|结果|可是|但是|可|但|等到|等|如果|只要|当|明明|这时)?"
    r"人(?:都|也|还|明明|已经|早就|早已|刚刚|刚|就|却|又){0,3}"
    r"(?:停了|一停)(?:之后|以后|后|的时候|时|呢|吗|啊|吧)?"
    r"(?=$|[,\n。.!?:;、…—”’」』)]|手机|计步器|步数|屏幕)"
)


def narration_wording_issue(text):
    """Return an actionable diagnostic without echoing any private script text."""
    if not isinstance(text, str):
        return None
    normalized = unicodedata.normalize("NFKC", text)
    normalized = re.sub(r"<([^<>|\n]+)\|[^<>\n]+>", r"\1", normalized)
    compact = "".join(char for char in normalized if char == "\n" or
                      (not char.isspace() and unicodedata.category(char) != "Cf"))
    if _BARE_STOP.search(compact) or _BARE_STOP.search(compact.replace("\n", "")):
        return ("ambiguous_spoken_action: name the activity that stopped before the pause. "
                "For walking, say 停下脚步 or 没再往前走. Check the rest of the narration and captions.")
    return None
