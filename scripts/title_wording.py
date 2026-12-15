"""High-confidence Mandarin title errors. A clean scan still needs a read-through."""
import re
import unicodedata


if __package__:
    from .narration_wording import production_disclaimer_issue
else:
    from narration_wording import production_disclaimer_issue


# Check clause starts so an explicit actor or beneficiary (给自行车换大盘)
# stays intact. A machine doing something it actually does is a valid subject.
_MISPLACED_ACTOR = re.compile(
    r"(?:^|[,。!?:;、…“「《])(?:为什么|为啥|怎么|当)?(?:这辆|这部|一辆|一部)?"
    r"(?:(?:自行车|单车|公路车|山地车)(?:换|切|切换|拨)(?:到|上|至)?[大小](?:齿|牙)?盘"
    r"|电梯按(?:了|下|下了)?(?:开|关)门(?:键|按钮))"
)


def title_subject_for(topic, declared=None):
    """Use the reviewed everyday name, which can differ from a technical topic label."""
    if declared is not None:
        return declared
    if not isinstance(topic, str) or not re.search(r"[\u3400-\u9fff]", topic):
        return None
    # Older bicycle decisions used labels such as 自行车变速 without a subject field.
    # Never infer a host from an isolated part such as 链条 or 变速杆.
    if topic.strip() in {"自行车变速", "自行车换挡", "自行车换档"}:
        return "自行车"
    return topic.strip()


def _compact(text):
    return "".join(ch for ch in unicodedata.normalize("NFKC", text)
                   if not ch.isspace() and unicodedata.category(ch) != "Cf")


def title_wording_issue(*fields, title_subject=None):
    """Check the actual title independently of its cover, topic label and search terms."""
    if issue := production_disclaimer_issue("\n".join(f for f in fields if isinstance(f, str))):
        return issue
    if title_subject is not None:
        if not isinstance(title_subject, str) or not _compact(title_subject) or title_subject.lstrip().startswith("<"):
            return "title wording requires a concrete everyday name in title_subject"
        title_subject = _compact(title_subject)
    for field in fields:
        if not isinstance(field, str):
            continue
        text = _compact(field)
        if _MISPLACED_ACTOR.search(text):
            return ("title wording: the object reads as the operator. Rewrite the action in everyday "
                    "Chinese and name the observable result. Distinguish operating a control from replacing a part.")
        if title_subject and re.search(r"[\u3400-\u9fff]", text) and title_subject not in text:
            return ("title wording omits title_subject. Name the featured object or phenomenon "
                    "in the title itself, in a natural grammatical role.")
    return None
