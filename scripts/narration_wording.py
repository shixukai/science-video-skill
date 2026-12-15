"""Narrow audience wording screens. Meaning still needs independent review."""
import re
import unicodedata


_BARE_STOP = re.compile(
    r"(?:^|[,\n。.!?:;、…—“‘「『(])"
    r"(?:所以|于是|结果|可是|但是|可|但|等到|等|如果|只要|当|明明|这时)?"
    r"人(?:都|也|还|明明|已经|早就|早已|刚刚|刚|就|却|又){0,3}"
    r"(?:停了|一停)(?:之后|以后|后|的时候|时|呢|吗|啊|吧)?"
    r"(?=$|[,\n。.!?:;、…—”’」』)]|手机|计步器|步数|屏幕)"
)


_ZH = str.maketrans("這裡僅為實機體結構圖畫動說與準際於聯來簡樣佈設計內參現並還讓觀眾備",
                    "这里仅为实机体结构图画动说与准际于联来简样布设计内参现并还让观众备")

# Require both a depiction cue and a denial about the object, or a stock
# production aside. "示意", "模型", scale and uncertainty are not bans.
_DEPICTION = (
    r"(?:(?:示意|演示)(?:一下|图|动画|模型)?|简化的?(?:图|模型|动画)|"
    r"动画|画面|这张图|本图|这个模型|本模型|这里画的|原理展示)"
)
_NOT_REAL = (
    r"(?:这|它|而|但|并|也|都){0,3}(?:不是|非|不代表|不等于|不等同于|不反映|不对应)"
    r"(?:实机|真机|实物|原机|实际|真实)(?:上|中|内)?的?(?:设备|真实|实际)?(?:内部|机械)?的?"
    r"(?:结构|构造|布局|装配|机构|设计|样貌|样子|部件|零件)"
    r"(?!的|本身|引起|导致|发生|变形|变化|故障|问题|尺寸)"
)
_SKETCH = r"(?:一个|一张|一段)?(?:简化的?)?(?:联动|工作|运动|机械)?(?:原理|结构|机制)(?:示意|演示)(?!图[中上里的])"
_DISCLAIMER = re.compile(
    _DEPICTION + _NOT_REAL
    + r"|(?:只是|仅是|只作|仅作|仅供|仅为)" + _SKETCH
    + r"|(?:本片|本图|动画|画面|这张图)(?:只|仅)(?:是|为|作|供|做)(?:示意|演示|参考)"
      r"|(?:只是|仅仅是|只作|仅作|仅供|仅为)(?:一个|一张)?(?:简化的?)?示意图(?![中上里的])"
      r"|(?:动画|画面|本图|示意图)与实物(?:不符|有出入)"
      r"|(?:结构|构造|布局)请?以实物为准"
      r"|(?:由于|受限于)(?:建模|渲染|模型)(?:条件|精度|限制|所限)(?:这里|我们)?(?:做了简化|省略了细节)"
      r"|(?:为了?|为便于|为方便|为了方便)(?:大家|观众)?(?:理解|看清)(?:这里|我们)?(?:做了简化|简化了结构|省略了细节)"
      r"|this(?:animation|diagram|rendering|illustration)isforillustration(?:purposes)?only"
      r"|(?:schematic|illustration|animation|diagram)(?:and|but|is)?"
      r"(?:not|ratherthan|doesnot(?:represent|depict|show))the(?:actual|real)(?:structure|mechanism|assembly)"
)


def _spoken_text(text):
    normalized = unicodedata.normalize("NFKC", text)
    return re.sub(r"<([^<>|\n]+)\|[^<>\n]+>", r"\1", normalized)


def production_disclaimer_issue(text):
    """Screen audience words, not cue timecodes, review notes or private ledgers."""
    if not isinstance(text, str):
        return None
    words = re.sub(r"</?(?:b|i|u|font|c|v|lang|ruby|rt)\b[^<>]*>", "", _spoken_text(text), flags=re.I)
    joined = "".join(ch for ch in words if ch.isalnum()).casefold().translate(_ZH)
    if _DISCLAIMER.search(joined):
        return ("production_disclaimer: verify or replace the shot and explain the supported "
                "action. Never hide a misleading depiction by deleting a line or a required disclosure.")
    return None


def narration_wording_issue(text):
    """Return an actionable diagnostic without echoing any private script text."""
    if not isinstance(text, str):
        return None
    if issue := production_disclaimer_issue(text):
        return issue
    normalized = _spoken_text(text)
    compact = "".join(char for char in normalized if char == "\n" or
                      (not char.isspace() and unicodedata.category(char) != "Cf"))
    if _BARE_STOP.search(compact) or _BARE_STOP.search(compact.replace("\n", "")):
        return ("ambiguous_spoken_action: name the activity that stopped before the pause. "
                "For walking, say 停下脚步 or 没再往前走. Check the rest of the narration and captions.")
    return None
