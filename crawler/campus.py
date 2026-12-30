"""Edition-bound Chinese university notices. A campus process is not an open public call."""

from dataclasses import dataclass
from hashlib import sha256
from unicodedata import normalize

from bs4 import BeautifulSoup

from crawler.details import detail, material, money
from crawler.nexus import Record, bounds, moment

DMU = "dlmu-msem"
DUT = "dlut-international"
DMU_URL = "https://www.dlmu.edu.cn/info/1665/212808.htm"
DUT_URL = "https://dutdice.dlut.edu.cn/info/1007/"
WORCESTER = DUT_URL + "22290.htm"
EXCHANGE = DUT_URL + "22280.htm"
AACHEN = DUT_URL + "22010.htm"
URLS = {DMU: (DMU_URL,), DUT: (WORCESTER, EXCHANGE, AACHEN)}
ISSUER = {DMU: "大连海事大学", DUT: "大连理工大学国际合作与交流处"}


@dataclass(frozen=True)
class Notice:
    identifier: str
    heading: str
    issued: str
    digest: str
    deadline: str
    kind: str
    location: str
    area: str
    section: str
    eligibility: str
    opens: str = ""


# Hash only the visible article container, independent of hit counters and menus.
# A changed clause anywhere in that article needs a new assessment. In particular,
# never silently substitute the issue year for a contradictory recommendation date.
NOTICES = {
    DMU_URL: Notice(
        "dlmu-msem-2027",
        "海事管理（海上安全与环境管理）硕士项目——2027年5月入学报名通知",
        "2026-11-17",
        "eabd224a32d74dc4abfd45f204154cdb742755d90a7cffde25c9e6c9d6b76b5a",
        "2027-05-05",
        "master's programme",
        "中国大连",
        "Maritime safety and environmental management",
        "报名条件、报名时间与材料、项目费用",
        "本科学历及学士学位，或专科学历且持无限航区船长或轮机长适任证书并具备相应资历。"
        "英语成绩须在两年内且由考试机构送分。须核实个人资历和报名渠道。",
    ),
    WORCESTER: Notice(
        "dlut-worcester-2027",
        "（短期项目）2027年牛津大学伍斯特学院暑期证书课程报名通知",
        "2026-12-17",
        "5290084d51fa572c9eefc93f4d046c372782dc89479c6ea80584e1d041570012",
        "2027-03-30",
        "summer_school",
        "英国牛津",
        "",
        "四、项目费用，五、报名方式",
        "大连理工大学在读本科生或研究生，专业不限。英文登记后还需办理校内申请。",
    ),
    EXCHANGE: Notice(
        "dlut-csc-exchange-2027",
        "（国家资助项目）关于启动2027年与莫斯科大学互换奖学金、与圣彼得堡大学互换奖学金遴选工作的通知",
        "2026-12-17",
        "f8c60d2b66d7563513150f9d0b6f8651ca561ff17f55a9f157dd451f07e15ae7",
        "2027-01-05",
        "exchange",
        "俄罗斯",
        "",
        "一、申请时间及方式，二、申报指南",
        "大连理工大学校内申请与学校推荐。联合培养博士生、访问学者、赴圣彼得堡攻读博士分别核实。"
        "公告中的推荐公函年份早于本轮，须向校方确认。",
        opens="2026-12-21",
    ),
    AACHEN: Notice(
        "dlut-rwth-early-2027",
        "（项目通知）德国亚琛工业大学4+2联合培养项目",
        "2026-11-23",
        "799cc136b52c74ab3c3b0a977c2373f80d3b6b58a19b06057791eb4c392d2ba4",
        "2026-12-31",
        "exchange",
        "中国、德国亚琛",
        "Mechanical engineering, robotics, battery systems, materials and energy",
        "二、项目介绍及选拔要求，三、项目咨询与报名（2027 年度提前批）",
        "大连理工大学校际项目，面向本科一至四年级理工科学生。具体专业、品行、健康及校际资格须复核。"
        "语言可经口试替代，后续硕士入学另有考试要求。",
    ),
}


def compact(text):
    return "".join(normalize("NFKC", text).split())


def fields(edition):
    return dict(id=edition.identifier, posted=edition.issued, article_sha256=edition.digest)


def page(key, body):
    soup = BeautifulSoup(body, "lxml")
    blocks = soup.select(".v_news_content")
    if len(blocks) != 1 or len(soup.select("title")) != 1:
        raise ValueError("Ambiguous university notice")
    title = compact(soup.title.get_text())
    digest = sha256(compact(blocks[0].get_text()).encode()).hexdigest()
    text = compact(soup.get_text())
    for url in URLS[key]:
        notice = NOTICES[url]
        published = "发布时间:" if key == DMU else "时间:"
        if (
            title == compact(notice.heading + "-" + ISSUER[key])
            and compact(notice.heading) + published + notice.issued in text
            and digest == notice.digest
        ):
            return [fields(notice)]
    raise ValueError("Review changed university notice, terms or edition")


def charge(kind, label, amount, currency="CNY", **conditions):
    return money(kind, label, currency=currency, minimum=amount, maximum=amount, **conditions)


def particulars(url):
    if url == DMU_URL:
        return dict(
            facts={
                "language": "IELTS 学术类 ≥6，TOEFL iBT ≥80/120，ITP Plus for China ≥4/6，"
                "或 Duolingo ≥110。须官方送分，成绩两年内有效。",
                "payment": "全部费用于开学报到时一次缴清。",
            },
            money=[
                charge("registration_fee", "报名费 CNY 200", 200, period="registration"),
                charge("tuition", "学费 CNY 115,000", 115000, period="programme"),
                charge("fee", "教材 CNY 5,000", 5000, period="programme"),
                charge("accommodation", "住宿费 CNY 2,400（一年）", 2400, period="year"),
            ],
            materials=[
                material("id", "身份证，中英文"),
                material("other", "中英文学历、学位证书，应届生交在读证明"),
                material("other", "学信网学历认证报告，中文"),
                material("transcript", "中英文本科成绩单"),
                material("language", "英文成绩证明原件及官方送分"),
                material("other", "船员适任证书（如有），中英双语或英文", "conditional"),
                material("statement", "英文个人陈述"),
                material("motivation", "英文学习计划与动机说明"),
                material("references", "英文推荐信"),
                material("other", "材料初审合格后参加全英文线上面试", "later"),
            ],
        )
    if url == WORCESTER:
        return dict(
            facts={"institution": "仅限大连理工大学在读学生，须走校内流程。"},
            money=[
                charge(
                    "fee",
                    "两周课程套餐 GBP 4,430，大连理工大学学生可优惠至 GBP 3,930",
                    4430,
                    "GBP",
                    period="two weeks",
                    covers="学费、文化活动、住宿、早餐及告别晚餐",
                    conditions="本校学生可减 GBP 500。旅费、签证、保险及其他餐费等自理。",
                ),
            ],
            materials=[
                material("other", "英文个人报名信息"),
                material("other", "校内学生出国（境）交流项目申请"),
            ],
        )
    if url == EXCHANGE:
        return dict(
            facts={
                "institution": "大连理工大学校内受理，须由学校推荐。",
                "timeline_conflict": "校内申请至 2027-01-05。国家平台 2027-01-05 0 时至 "
                "01-16 14 时。推荐函日期写作 2026-01-18，与本轮冲突。",
            },
            materials=[
                material("other", "校内学生出国（境）交流项目申请"),
                material("nomination", "学校提交正式推荐公函和初选名单", "later"),
            ],
        )
    if url != AACHEN:
        raise ValueError("Unknown university notice")
    return dict(
        facts={
            "institution": "大连理工大学与亚琛工业大学合作项目，须核实校际资格。",
            "language": "申请可用大学英语四级或六级、雅思 6.0 以上、托福至少 72 分，"
            "未达到者另可申请口试并通过。",
            "admission": "后续硕士入学须雅思至少 6.0 或托福至少 90，并修完规定课程且通过考试。",
        },
        money=[
            charge("tuition", "本科阶段在线课程 EUR 9,500", 9500, "EUR", period="undergraduate"),
            charge(
                "tuition",
                "硕士两年学费 EUR 24,000",
                24000,
                "EUR",
                period="two years",
                conditions="可争取 10% 早鸟学费减免或奖学金减免，未保证。",
            ),
            charge("fee", "境内培训及管理费 CNY 38,000", 38000),
        ],
        materials=[
            material("other", "报名表"),
            material("other", "前置培训管理协议"),
        ],
    )


def record(key, capture):
    url = capture["url"]
    if url not in URLS[key]:
        raise ValueError("Unregistered university notice")
    notice = NOTICES[url]
    if capture["rows"] != [fields(notice)]:
        raise ValueError("University notice does not match the receipt")
    doc = detail(capture, notice.section, **particulars(url))
    closed = moment(capture["observed"]) >= bounds(notice.deadline)[1]
    return Record(
        id=notice.identifier,
        source=key,
        url=url,
        title=notice.heading,
        organizer=ISSUER[key],
        edition="2027",
        program="2027 年度提前批" if url == AACHEN else "",
        kind=notice.kind,
        location=notice.location,
        field=notice.area,
        observed=capture["observed"],
        expires=doc["expires"],
        official=True,
        opens=notice.opens,
        deadline=notice.deadline,
        status="closed" if closed else "unknown",
        # This disagreement is about the sponsor's later paperwork. It cannot
        # move the campus deadline. Retain it in the facts even after archiving.
        conflicts=["nomination_deadline"] if url == EXCHANGE and not closed else [],
        evidence=dict(
            url=url,
            sha256=capture["sha256"],
            fields=capture["rows"][0],
            detail=doc,
            eligibility=notice.eligibility,
        ),
    )


def records(key, pages):
    if tuple(p["url"] for p in pages) != URLS[key]:
        raise ValueError("Incomplete or reordered university notices")
    return [record(key, p) for p in pages]


def conditions(row, flags, excluded):
    note = row.evidence["eligibility"]
    doc = row.evidence["detail"]
    clock = {"observed": doc["observed"], "expires": doc["expires"]}

    def test(op, field, evidence=note, **kwargs):
        return dict(op=op, field=field, evidence=evidence, **clock, **kwargs)

    def enrolled():
        return test("in", "enrollment", values=["enrolled", "final_year"])

    def language(toefl):
        proof = doc["facts"]["language"]
        return dict(
            op="any",
            args=[
                test("range", "ielts", proof, min=6),
                test("range", "toefl", proof, min=toefl),
                test("unknown", "language", proof),
            ],
        )

    if row.url == DMU_URL:
        # A profile cannot certify a captain's credentials, the type of test,
        # the validity period, or official transmission of the result.
        return dict(
            op="all",
            args=[
                dict(
                    op="any",
                    args=[
                        test("in", "degree", values=["bachelor", "本科"]),
                        test("unknown", "equivalent"),
                    ],
                ),
                test("unknown", "graduation_year"),
                language(80),
                test("unknown", "language"),
            ],
        )
    limitation = test("unknown", "institution_type", doc["facts"]["institution"])
    if row.url == EXCHANGE:
        return dict(
            op="all",
            args=[
                limitation,
                test("in", "nomination", values=["yes"]),
                test("unknown", "approval", doc["facts"]["timeline_conflict"], conflict=True),
            ],
        )
    flags.add("bachelor")
    if row.url == WORCESTER:
        flags.update(["master", "phd"])
        return dict(
            op="all",
            args=[
                limitation,
                enrolled(),
                test("in", "degree", values=["bachelor", "本科", "master", "硕士", "phd", "博士"]),
                test("unknown", "approval"),
            ],
        )
    if row.url != AACHEN:
        raise ValueError("Unregistered university conditions")
    return dict(
        op="all",
        args=[
            limitation,
            enrolled(),
            test("in", "degree", values=["bachelor", "本科"]),
            test("unknown", "discipline"),
            language(72),
            test("unknown", "approval"),
        ],
    )


def check_registry(config):
    for key, urls in URLS.items():
        spec = config["programme_review"]["sources"][key]
        if (
            spec["urls"] != list(urls)
            or config["feeds"][key] != [urls[0], urls[0], len(urls) + 1]
            or not spec["basis"]
            or not spec["scope"]
        ):
            raise ValueError("Unreviewed university notices")
