"""Rule-based field extraction with mandatory evidence.

Every extractor returns a value *and* the verbatim span it came from, so a
reader can re-check it. When a rule cannot decide, the value stays empty and a
warning code is emitted. Nothing here infers a fee, a prize or a licence from
"what such contests usually do".

Text arrives through :func:`crawler.extraction.textnorm.squash`, which folds
full-width punctuation into ASCII. The patterns below therefore terminate on
``.``, ``,`` and ``:`` rather than on ``。``, ``，`` and ``：``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from crawler.extraction.textnorm import normalize_title, squash, window
from crawler.models.opportunity import (
    EXCERPT_MAX,
    Eligibility,
    EntryFee,
    FieldEvidence,
    Organization,
    Prize,
)

EVIDENCE_METHODS = {"feed_field", "regex", "selector", "manual", "carry_forward"}
VERIFICATION_STATES = {"observed", "needs_review", "conflicted", "absent"}

_NUM = r"[0-9][0-9,]*(?:\.[0-9]+)?"
_UNIT_WORDS = "万元|万|元|人民币|RMB|CNY|美元|美金|USD|欧元|EUR|英镑|GBP"
_SYMBOLS = "¥￥$"
# One capture group holding the whole expression: either "$50" or "50元". A bare
# number is never money — the source has to mark it as such.
_AMOUNT = rf"(?:[{_SYMBOLS}]\s*{_NUM}|{_NUM}\s*(?:{_UNIT_WORDS}|[{_SYMBOLS}]))"
_AMOUNT_G = f"({_AMOUNT})"
_SCALE: dict[str, tuple[str, float]] = {
    "万元": ("CNY", 10_000),
    "万": ("CNY", 10_000),
    "元": ("CNY", 1),
    "人民币": ("CNY", 1),
    "RMB": ("CNY", 1),
    "CNY": ("CNY", 1),
    "美元": ("USD", 1),
    "美金": ("USD", 1),
    "USD": ("USD", 1),
    "欧元": ("EUR", 1),
    "EUR": ("EUR", 1),
    "英镑": ("GBP", 1),
    "GBP": ("GBP", 1),
    "¥": ("CNY", 1),
    "￥": ("CNY", 1),
    "$": ("USD", 1),
}


@dataclass(slots=True)
class Hit:
    """An extracted value plus its evidence and any doubts about it."""

    value: Any = None
    excerpt: str = ""
    method: str = "regex"
    span: tuple[int, int] | None = None
    warnings: list[tuple[str, str]] = field(default_factory=list)
    state: str = "observed"

    @property
    def found(self) -> bool:
        if self.value is None:
            return False
        if isinstance(self.value, (tuple, list, str)):
            return len(self.value) > 0
        return True

    def evidence(self, source_url: str, observed_at: datetime) -> FieldEvidence:
        """Internal tags like ``regex:fee`` map onto the schema vocabulary."""
        base = self.method.split(":", 1)[0]
        if base not in EVIDENCE_METHODS:
            base = "regex"
        return FieldEvidence(
            source_url=source_url,
            observed_at=observed_at,
            excerpt=self.excerpt[:EXCERPT_MAX] or None,
            method=base,
            state=self.state if self.state in VERIFICATION_STATES else "observed",
        )


def money(expr: str) -> tuple[float, str] | None:
    """Parse one marked money expression into ``(amount, ISO-4217 code)``."""
    text = expr.strip()
    number = re.search(_NUM, text)
    if not number:
        return None
    amount = float(number.group(0).replace(",", ""))
    rest = text.replace(number.group(0), " ")
    for token, (code, scale) in _SCALE.items():
        if token in rest:
            return amount * scale, code
    if any(sym in rest for sym in _SYMBOLS):
        return amount, "USD"
    return None


# ---------------------------------------------------------------- fee ----

_FEE_FREE = re.compile(
    r"(?:免收|不(?:收取|收)|无需缴纳?|无须缴纳?|不收)(?:任何)?(?:报名|参赛|参评|评审|投稿)?(?:费|费用|收费)"
    r"|(?:报名|参赛|投稿|评审)费(?:用)?\s*(?:为|是|:)?\s*(?:无|零|0)(?:元|元人民币)?"
    # Squash folds the full-width colon, so a fee line ending in the waiver word
    # reaches this pattern with an ASCII separator at most.
    r"|(?:报名|参赛|参评|评审|投稿|入赛|入场)费(?:用)?\s*(?:为|是|:)?\s*(?:完全|全程)?免费"
    r"|免费(?:参加|参赛|报名|参与|投稿|加入|入赛|注册|入场)"
    r"|(?:no|without|free of)\s+(?:any\s+)?(?:charge|cost)"
    r"|\bno\s+(?:any\s+)?(?:registration|entry|participation|submission|contest|competition)?\s*fee\b"
    r"|(?:registration|entry|participation|submission)\s+fee\s+(?:is|:|of)?\s*(?:free|none|waived|\$?\s*0\b)"
    r"|\bfree\s+to\s+(?:enter|join|participate|compete)\b",
    re.I,
)
# Each pattern exposes exactly one group: the money expression.
_FEE_PAID = [
    re.compile(
        r"(?:报名|参赛|参评|评审|投稿|入场|团队|组队|选手)(?:费|费用)\s*(?:为|是|:)?\s*"
        + _AMOUNT_G,
        re.I,
    ),
    re.compile(r"(?:registration|entry|participation)\s+fee\s+(?:of|:|is)?\s*" + _AMOUNT_G, re.I),
    re.compile(r"(?:收费|缴纳|支付|收取)\s*(?:人民币|RMB|CNY)?\s*" + _AMOUNT_G, re.I),
    re.compile(_AMOUNT_G + r"\s*(?:/|每)\s*(?:人|队|组|队伍|team|person|entrant)", re.I),
]
_FEE_UNDECIDED = re.compile(
    r"(?:费用|报名费|参赛费)[^.;\n]{0,24}(?:待定|另行(?:通知|公布)|以.{0,12}为准)", re.I
)
# Deposits, shipping and travel costs are not entry fees.
_FEE_NEGATIVE_CONTEXT = re.compile(
    r"(押金|保证金|违约|罚款|邮费|工本费|快递|交通|住宿|餐费|报销|退还|cost)", re.I
)


def extract_fee(text: str) -> Hit:
    """``unknown`` unless the source says otherwise. Silence is never ``free``."""
    folded = squash(text)
    paid: list[re.Match] = []
    for pattern in _FEE_PAID:
        for m in pattern.finditer(folded):
            around = folded[max(0, m.start() - 20) : m.end() + 10]
            if _FEE_NEGATIVE_CONTEXT.search(around):
                continue
            paid.append(m)
    paid.sort(key=lambda m: m.start())
    free_match = _FEE_FREE.search(folded)
    undecided = _FEE_UNDECIDED.search(folded)

    if paid:
        m = paid[0]
        parsed = money(m.group(1))
        if parsed is None:  # pragma: no cover - _AMOUNT guarantees a marked figure
            return Hit(EntryFee(status="unknown"), method="absent:fee", state="absent")
        amount, code = parsed
        if amount == 0:
            # "参赛费为 0 元" is a stated waiver, not a paid entry.
            return Hit(
                EntryFee(status="free"),
                excerpt=window(folded, m.start(), m.end(), pad=25),
                method="regex:fee",
                span=(m.start(), m.end()),
            )
        warnings: list[tuple[str, str]] = []
        if free_match:
            warnings.append(
                (
                    "fee_partially_free",
                    "the notice mentions both a waiver and a fee; the paid amount is recorded",
                )
            )
        return Hit(
            EntryFee(
                status="paid", amount=amount, currency=code, note=squash(m.group(0))[:200] or None
            ),
            excerpt=window(folded, m.start(), m.end(), pad=25),
            method="regex:fee",
            span=(m.start(), m.end()),
            warnings=warnings,
        )
    if free_match:
        return Hit(
            EntryFee(status="free"),
            excerpt=window(folded, free_match.start(), free_match.end(), pad=25),
            method="regex:fee-free",
            span=(free_match.start(), free_match.end()),
        )
    if undecided:
        return Hit(
            EntryFee(status="unknown", note=squash(undecided.group(0))[:200] or None),
            excerpt=undecided.group(0)[:EXCERPT_MAX],
            method="regex:fee-undecided",
            span=(undecided.start(), undecided.end()),
            warnings=[
                ("fee_undecided", "the source defers the fee; recorded as unknown, not free")
            ],
            state="needs_review",
        )
    return Hit(
        EntryFee(status="unknown"),
        method="absent:fee",
        warnings=[("fee_not_stated", "the source does not state whether entry costs anything")],
        state="absent",
    )


# -------------------------------------------------------------- prize ----

_PRIZE_TOTAL = re.compile(
    r"(?:总奖金|奖金总额|奖金池|奖池|total\s+prize(?:\s+pool)?|prize\s+pool)[^0-9¥￥$]{0,16}"
    + _AMOUNT_G,
    re.I,
)
_PRIZE_AWARD = re.compile(
    r"(特等奖|冠军队|冠军|金奖|一等奖|二等奖|三等奖|银奖|铜奖|季军|大奖|grand\s+prize|first\s+prize|winner)"
    r"[^0-9¥￥$]{0,16}" + _AMOUNT_G,
    re.I,
)
_PRIZE_MENTION = re.compile(
    r"(?:奖金|奖品|奖励|prize|award|bounty)[^.\n]{0,60}?(?:"
    + _UNIT_WORDS
    + r"|["
    + _SYMBOLS
    + r"])",
    re.I,
)


def extract_prize(
    text: str, *, total_hint: float | None = None, currency_hint: str | None = None
) -> Hit:
    """An amount is recorded only with a stated basis: one award, or the whole pool."""
    if total_hint is not None:
        if total_hint <= 0:
            return Hit(
                Prize(amount_basis="unknown"),
                excerpt=f"total prize purse = {total_hint}",
                method="selector:attribute",
                warnings=[("prize_zero", "the source listing reports no prize purse")],
            )
        return Hit(
            Prize(
                description=f"Total prize purse stated by the source listing: {total_hint:,.0f}",
                amount=float(total_hint),
                currency=currency_hint or "USD",
                amount_basis="total_pool",
            ),
            excerpt=f"total prize purse = {total_hint:,.0f}",
            method="selector:attribute",
        )

    folded = squash(text)
    total = _PRIZE_TOTAL.search(folded)
    if total and (parsed := money(total.group(1))):
        amount, code = parsed
        return Hit(
            Prize(
                description=squash(total.group(0))[:200] or None,
                amount=amount,
                currency=code,
                amount_basis="total_pool",
            ),
            excerpt=window(folded, total.start(), total.end(), pad=20),
            method="regex:prize-total",
            span=(total.start(), total.end()),
            warnings=[("prize_is_pool", "the figure is a total pool, not a per-award amount")],
        )

    award = _PRIZE_AWARD.search(folded)
    if award and (parsed := money(award.group(2))):
        amount, code = parsed
        return Hit(
            Prize(
                description=squash(award.group(0))[:200] or None,
                amount=amount,
                currency=code,
                amount_basis="single_award",
            ),
            excerpt=window(folded, award.start(), award.end(), pad=20),
            method="regex:prize-award",
            span=(award.start(), award.end()),
        )

    mention = _PRIZE_MENTION.search(folded)
    if mention:
        return Hit(
            Prize(description=squash(mention.group(0))[:240] or None),
            excerpt=mention.group(0)[:EXCERPT_MAX],
            method="regex:prize-text",
            span=(mention.start(), mention.end()),
            warnings=[
                (
                    "prize_basis_unknown",
                    "a prize is described but no unambiguous amount and basis were parsed; "
                    "no figure recorded",
                )
            ],
            state="needs_review",
        )
    return Hit(
        Prize(amount_basis="unknown"),
        method="absent:prize",
        warnings=[("prize_not_stated", "the source does not state a prize")],
        state="absent",
    )


# --------------------------------------------------------- organizers ----

_LABELS: tuple[tuple[str, str], ...] = (
    ("主办单位", "organizer"),
    ("主办方", "organizer"),
    ("主赛单位", "organizer"),
    ("发起单位", "organizer"),
    ("主办", "organizer"),
    ("organized by", "organizer"),
    ("presented by", "organizer"),
    ("convened by", "organizer"),
    ("承办单位", "co_organizer"),
    ("承办", "co_organizer"),
    ("执行单位", "co_organizer"),
    ("hosted by", "co_organizer"),
    ("co-organized by", "co_organizer"),
    ("协办单位", "co_organizer"),
    ("协办", "co_organizer"),
    ("支持单位", "sponsor"),
    ("指导单位", "sponsor"),
    ("co-sponsored by", "sponsor"),
    ("sponsored by", "sponsor"),
)
_LABEL_SPLIT = re.compile(r"[、,/&]| 和 | 与 | and ")
# ASCII terminators, and 、 is a list separator here rather than an end of run.
_LABEL_STOP = re.compile(r"[.;:!?|]")
# squash() folds newlines into spaces, so runs are bounded by the next label
# instead of by the end of the line.
_LABEL_SCAN = re.compile(
    "|".join(re.escape(label) for label in sorted(dict(_LABELS), key=len, reverse=True)),
    re.I,
)
_LABEL_SUFFIX = re.compile(r"^(?:单位|方)?\s*(?::|为|是)?\s*")
_NAME_NOISE = ("如下", "见附件", "见附表", "见下文", "名单", "有关")
_ROLE_OF = {label.lower(): role for label, role in _LABELS}


def _clean_org(raw: str) -> str | None:
    name = squash(raw).replace("《", "").replace("》", "").strip(' ：:,.-、。"\u0027')
    if not (3 <= len(name) <= 60):
        return None
    if re.fullmatch(r"[\d\s\-/.:%]+", name):
        return None
    if any(noise in name for noise in _NAME_NOISE):
        return None
    if re.search(r"(费|奖金|日期|时间|地址|邮箱)$", name):
        return None
    if re.search(r"[\u3400-\u9fff]", name):
        if re.search(
            "享有|有权|负责|解释|组织开展|参会|授权|不得|要求|应当|联系|费用|版权|。", name
        ):
            return None
        if not re.search(
            r"(大学|学院|协会|学会|联合会|委员会|公司|集团|"
            r"中心|研究院|研究所|出版社|杂志社|报社|基金会|文联|作协|政府|"
            r"教育厅|局|馆|学校|分会|团委|组委会|办公室|"
            r"团体|实验室|总社|宣传部|诗刊社)(?:\([^()]{2,24}\))?$",
            name,
        ):
            return None
    elif not re.fullmatch(r"[A-Z][A-Za-z0-9-]{2,35}", name) and not re.search(
        r"\b(University|Association|Institute|Society|Foundation|College|Inc|Lab)\b", name, re.I
    ):
        return None
    return name


def extract_organizations(text: str) -> tuple[list[Organization], list[Organization], Hit]:
    """Label-driven only. A name in the title is never treated as the organizer."""
    primary: list[Organization] = []
    others: list[Organization] = []
    evidence: list[str] = []
    seen: set[str] = set()

    # Each source line is its own label run: "承办单位:X" must not extend into
    # the following "报名费:200元".
    lines = re.split(r"[\r\n]+", text or "")
    for pos, line in enumerate(lines):
        folded = re.sub(r"([主承协])\s+办", r"\1办", squash(line))
        if re.match(r"^[主承协]办(?:单位|方)?:", folded):
            for following in lines[pos + 1 : pos + 7]:
                if _LABEL_SCAN.search(following) or not _clean_org(following):
                    break
                folded += ("、" if not folded.endswith(":") else "") + squash(following)
        if not folded:
            continue
        matches = list(_LABEL_SCAN.finditer(folded))
        for index, m in enumerate(matches):
            role = _ROLE_OF.get(m.group(0).lower(), "organizer")
            if re.search("[主承协]办", m.group()) and not re.match(
                r"\s*(?:[:为是]|$|\s)", folded[m.end() :]
            ):
                continue
            boundary = matches[index + 1].start() if index + 1 < len(matches) else m.end() + 120
            tail = _LABEL_SUFFIX.sub("", folded[m.end() : boundary])
            stop = _LABEL_STOP.search(tail)
            chunk = (tail[: stop.start()] if stop else tail[:90]).strip(" ：:,.-、")
            names = [n for n in (_clean_org(part) for part in _LABEL_SPLIT.split(chunk)) if n]
            if not names or len(names) > 6:
                continue
            for name in names:
                key = normalize_title(name)
                if key in seen:
                    continue
                seen.add(key)
                org = Organization(
                    name=name, role="organizer" if role == "organizer" else "co_organizer"
                )
                (primary if role == "organizer" else others).append(org)
            evidence.append(f"{m.group(0)}: {chunk}"[:120])
        if len(primary) + len(others) >= 10:
            break

    if not primary:
        for m in re.finditer(
            r"(?:^|[，,。\n])(?:由)?([^，,。；;\n]{3,110}?)(?:联合举办|共同举办|联合开展|现组织开展)",
            (text or "")[:1200],
        ):
            parts = re.split(r"、|(?<=[会社局院学])(?:与|和)", m[1])
            names = [_clean_org(part) for part in parts]
            if 0 < len(names) <= 6 and all(names):
                primary = [Organization(name=n, role="organizer") for n in names]
                evidence.insert(0, m[0])
                break
    hit = Hit(
        value=(primary, others),
        excerpt=" | ".join(evidence[:3])[:EXCERPT_MAX],
        method="regex:org-label",
        state="observed" if (primary or others) else "absent",
    )
    if not primary:
        hit.warnings.append(("organizer_not_stated", "no organizer label appears in the text"))
    return primary, others, hit


# ------------------------------------------------------- eligibility ----

_STUDENT_YES = re.compile(
    r"(?:面向|限|对|招收)?.{0,6}(?:在校|高校|大学|全日制)(?:大学生|学生|研究生|本科生)"
    r"|(?:中小学|小学|初中|高中|中职|高职)(?:生|学校学生)|学生组|青年学生|在校生|undergraduate|student-only",
    re.I,
)
_STUDENT_NO = re.compile(
    r"面向社会|面向(?:全体|全球|国内)社会|公开征集|不限(?:身份|年龄|职业)|无年龄(?:限制|要求)|社会各界"
)
_INDIVIDUAL = re.compile(r"个人(?:可|可以|报名|参赛|参加|投稿)|以个人(?:名义|身份)?|面向个人")
_TEAM = re.compile(
    r"(?:团队|组队)(?:报名|参赛|参加)?|集体(?:报名|参赛|参加|投稿)|以团队(?:形式|名义)?|(?:2|3|4|5|六|五|四|三|两)人.{0,6}组队"
)
_NO_INDIVIDUAL = re.compile(
    r"(?:不(?:接受|允许)|须|需|必须)(?:以)?团队|不接受个人报名|须组团|仅限团队"
)
_REGION_WORLD = re.compile(
    r"面向(?:全球|世界|国际)|全球(?:征集|范围)|\binternationally\b|\bworldwide\b|\bglobal\b", re.I
)
_REGION_CN = re.compile(r"面向(?:全国|国内|中国)|全国(?:范围|高校)|\bdomestic\b", re.I)
_REGION_LIMIT = re.compile(
    r"(?:限|仅面向|面向)\s*([^\s.,;:、，。]{2,10}?(?:省|市|自治区|特别行政区))"
)


def extract_eligibility(text: str) -> Hit:
    section = re.search(
        r"(?:征集对象|征稿对象|参赛对象|报名条件|参赛资格|申请资格)[:：\s]+"
        r"(.{4,220}?)(?=\s+[二三四五六]、|$)",
        text,
        re.S,
    ) or re.search(
        r"(?:征集对象|征稿对象|参赛对象|报名条件|参赛资格|申请资格)[:：\s]+[^。]{4,180}"
        r"|(?:欢迎|诚邀)[^。]{2,70}踊跃(?:参与|投稿)",
        text,
    )
    section = section or re.search(r"面向学术界公开征集[^。，,]{2,45}", text)
    folded = squash(section[0] if section else text)
    student = "unknown"
    if _STUDENT_YES.search(folded) and not _STUDENT_NO.search(folded):
        student = "yes"
    elif _STUDENT_NO.search(folded):
        student = "no"

    if "成人组" in folded and "校园组" in folded:
        student = "no"
    team_forced = bool(_NO_INDIVIDUAL.search(folded))
    individual = "no" if team_forced else ("yes" if _INDIVIDUAL.search(folded) else "unknown")
    team = "yes" if (_TEAM.search(folded) or team_forced) else "unknown"

    regions: list[str] = []
    if _REGION_WORLD.search(folded):
        regions = ["worldwide"]
    elif _REGION_CN.search(folded):
        regions = ["CN"]
    else:
        for m in _REGION_LIMIT.finditer(folded):
            token = squash(m.group(1)).strip(" ：:,、。")
            if 2 <= len(token) <= 12 and token not in regions:
                regions.append(token)

    anchor = next(
        (
            found
            for found in (
                _INDIVIDUAL.search(folded),
                _STUDENT_YES.search(folded),
                _TEAM.search(folded),
                _REGION_LIMIT.search(folded),
            )
            if found
        ),
        None,
    )
    note = window(folded, anchor.start(), anchor.end(), pad=30, limit=240) if anchor else None
    if section:
        note = folded[:240]
    hit = Hit(
        value=Eligibility(
            student_only=student,
            individual_allowed=individual,
            team_allowed=team,
            regions=regions[:20],
            note=note or None,
        ),
        excerpt=note or "",
        method="regex:eligibility",
        state="observed" if note else "absent",
    )
    if individual == "unknown":
        hit.warnings.append(
            (
                "eligibility_individual_unknown",
                "the source does not say whether one may enter alone",
            )
        )
    return hit


def _sentences(text: str, *, min_len: int = 8) -> list[str]:
    """Line- and punctuation-bounded plain sentences, for quotable evidence."""
    out: list[str] = []
    lines = re.split(r"[\r\n]+", text or "")
    for pos, line in enumerate(lines):
        folded = re.sub(r"([主承协])\s+办", r"\1办", squash(line))
        if re.match(r"^[主承协]办(?:单位|方)?:", folded):
            for following in lines[pos + 1 : pos + 7]:
                if _LABEL_SCAN.search(following) or not _clean_org(following):
                    break
                folded += ("、" if not folded.endswith(":") else "") + squash(following)
        if not folded:
            continue
        for part in re.split(r"(?<=[.;:!?])\s+", folded):
            if len(part.strip()) >= min_len:
                out.append(part)
    return out


_RIGHTS = re.compile(
    r"(版权所有|著作权|版权|知识产权|作品归属|使用权|独家授权|授权(?:我方|主办方|本平台|组委会)"
    r"|改编权|信息网络传播权|肖像权|不得(?:另行|重复)?投稿|不退稿|最终解释权|解释权归"
    r"|copyright|all rights reserved|licen[cs]e|ownership)",
    re.I,
)


def extract_copyright(text: str) -> Hit:
    """Verbatim rights wording only, never reduced to a licence name."""
    matches = [s for s in _sentences(text) if _RIGHTS.search(s)]
    if not matches:
        return Hit(
            value=None,
            method="absent:rights",
            warnings=[
                ("copyright_not_stated", "the notice says nothing about rights or licensing")
            ],
            state="absent",
        )
    sentence = squash(max(matches, key=len))[:EXCERPT_MAX]
    explicit = re.search(
        r"归.{0,6}(?:主办方|组委会|本平台|我方|社|公司)|授权|保留|copyright|licen[cs]e|ownership",
        sentence,
        re.I,
    )
    return Hit(
        value=sentence or None,
        excerpt=sentence,
        method="regex:rights",
        state="observed" if explicit else "needs_review",
        warnings=(
            []
            if explicit
            else [
                ("copyright_scope_unclear", "rights wording exists but its scope is not explicit")
            ]
        ),
    )


# ------------------------------------------------------- categories ----

_CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "design": ("设计竞赛", "设计大赛", "logo", "文创", "标识", "外观", "design", "branding"),
    "literature": (
        "剧本",
        "征诗",
        "写作大会",
        "征文",
        "文学",
        "诗歌",
        "散文",
        "小说",
        "征稿",
        "essay",
        "poetry",
        "writing",
    ),
    "photography": ("摄影", "影像", "照片", "photograph"),
    "academic_competition": ("学科竞赛", "数学竞赛", "olympiad", "数学建模", "挑战杯"),
    "engineering_competition": (
        "工程竞赛",
        "机器人",
        "智能车",
        "电子设计",
        "航天",
        "无人机",
        "robot",
    ),
    "ai_competition": (
        "人工智能",
        "机器学习",
        "深度学习",
        "大模型",
        "数据竞赛",
        "machine learning",
        "kaggle",
        " ai ",
    ),
    "hackathon": ("黑客松", "hackathon", "编程马拉松", "创客"),
    "innovation_entrepreneurship": (
        "创新创业",
        "创业",
        "互联网+",
        "创青春",
        "startup",
        "entrepreneur",
    ),
    "open_source": ("开源", "open source", "summer of code", "hacktoberfest"),
    "research_academic": (
        "科普作品",
        "科研",
        "学术",
        "论坛",
        "会议",
        "课题",
        "call for papers",
        "symposium",
        "workshop",
    ),
    "scholarship_grant": (
        "奖学金",
        "资助",
        "基金",
        "补助",
        "公费",
        "grant",
        "fellowship",
        "scholarship",
        "funding",
    ),
}
_LEAD_NOISE = re.compile(r"^(?:各|关于|为贯彻|为深入|根据|依据|为落实)")


def classify_categories(title: str, body: str) -> Hit:
    """Keyword scoring over the title (weighted) and the body. ``other`` if nothing matches."""
    title_fold = squash(title).lower()
    body_fold = squash(body[:2000]).lower()
    if re.search("学科建设|学术会议|论文征集|论文征稿|教育征文", title_fold):
        return Hit(value=["research_academic"], excerpt=title[:280], method="regex:keywords")
    if re.search("征稿|作品征集", title_fold):
        photo = re.search(r"天文摄影|摄影作品征集|摄影比赛", body_fold)
        if photo:
            return Hit(value=["photography"], excerpt=photo[0], method="regex:keywords")
    if (
        re.search("hack", title_fold)
        and "prize categories" in body_fold
        and "registration" in body_fold
    ):
        return Hit(value=["hackathon"], excerpt=body_fold[:280], method="regex:keywords")
    if re.search(r"hackathon|黑客松", title_fold):
        return Hit(value=["hackathon"], excerpt=title[:EXCERPT_MAX], method="regex:keywords")
    scores: dict[str, int] = {}
    matched: dict[str, str] = {}
    for category, words in _CATEGORY_KEYWORDS.items():
        score = 0
        for word in words:
            needle = word.lower()
            if not needle.strip():
                continue
            if needle in title_fold:
                score += 4
                matched.setdefault(category, needle.strip())
            occurrences = body_fold.count(needle)
            if occurrences and needle in title_fold:
                score += 1 + min(occurrences, 3)
                matched.setdefault(category, needle.strip())
        if score:
            scores[category] = score
    if not scores:
        return Hit(
            value=["other"],
            method="regex:keywords",
            state="needs_review",
            warnings=[("category_auto_other", "no category keyword matched; recorded as other")],
        )
    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    threshold = max(3, ranked[0][1] // 3)
    keep = [c for c, score in ranked if score >= threshold][:3] or [ranked[0][0]]
    return Hit(
        value=keep,
        excerpt=title[:EXCERPT_MAX],
        method="regex:keywords",
        warnings=[
            (
                "category_auto_assigned",
                "categories came from keywords, not from a source-stated label",
            )
        ],
    )


def extract_summary(text: str, *, meta: str | None = None, limit: int = 480) -> Hit:
    """Short plain-text summary: an explicit description first, else a body slice."""
    if meta and len(meta.strip()) >= 24:
        clean = squash(meta)
        return Hit(value=clean[:limit], excerpt=clean[:EXCERPT_MAX], method="feed_field")
    for para in re.split(r"\n{2,}", text or ""):
        clean = squash(para)
        if len(clean) >= 40 and not _LEAD_NOISE.search(clean[:12]):
            return Hit(value=clean[:limit], excerpt=clean[:EXCERPT_MAX], method="regex:body_slice")
    folded = squash(text or "")
    return Hit(
        value=folded[:limit] or None,
        excerpt=folded[:EXCERPT_MAX],
        method="regex:body_slice",
        state="needs_review" if folded else "absent",
    )


__all__ = [
    "Hit",
    "classify_categories",
    "extract_copyright",
    "extract_eligibility",
    "extract_fee",
    "extract_organizations",
    "extract_prize",
    "extract_summary",
    "money",
]
