"""High-confidence Mandarin title errors. A clean scan still needs a read-through."""
import re
import unicodedata


# Check clause starts so an explicit actor or beneficiary (给自行车换大盘)
# stays intact. A machine doing something it actually does is a valid subject.
_MISPLACED_ACTOR = re.compile(
    r"(?:^|[,。!?:;、…“「《])(?:为什么|为啥|怎么|当)?(?:这辆|这部|一辆|一部)?"
    r"(?:(?:自行车|单车|公路车|山地车)(?:换|切|切换|拨)(?:到|上|至)?[大小](?:齿|牙)?盘"
    r"|电梯按(?:了|下|下了)?(?:开|关)门(?:键|按钮))"
)


def title_wording_issue(*fields):
    """Check each title or complete question independently, never the search terms."""
    for field in fields:
        if not isinstance(field, str):
            continue
        text = unicodedata.normalize("NFKC", field)
        text = "".join(ch for ch in text if not ch.isspace() and unicodedata.category(ch) != "Cf")
        if _MISPLACED_ACTOR.search(text):
            return ("title wording: the object reads as the operator. Rewrite the action in everyday "
                    "Chinese and name the observable result. Distinguish operating a control from replacing a part.")
    return None
