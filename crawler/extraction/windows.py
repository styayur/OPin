"""Narrowly labelled programme windows, separate from generic prose dates."""

import re
from datetime import UTC, date, datetime


def windows(source, title, body, hints):
    if source == "cie":
        for pattern in (
            r"(\d{4})年(\d+)月(\d+)日前完成承办申请材料提交",
            r"标准申报日期截至(\d{4})年(\d+)月(\d+)日",
        ):
            if m := re.search(pattern, body):
                yield "registration_deadline", date(*map(int, m.groups())), m[0]
        if "会士候选人" in title and (
            m := re.search(r"于(\d{4})年(\d+)月(\d+)日(\d+):(\d+)前,将签字、盖章的提名表", body)
        ):
            from zoneinfo import ZoneInfo

            yield (
                "submission_deadline",
                datetime(*map(int, m.groups()), tzinfo=ZoneInfo("Asia/Shanghai")),
                m[0],
            )
        if (
            "高级会员评定" in title
            and (year := re.search(r"(\d{4})年第四季度", title))
            and (m := re.search(r"四季度评定,受理截止时间为(\d+)月(\d+)日", body))
        ):
            yield "registration_deadline", date(int(year[1]), *map(int, m.groups())), m[0]
        if "ISBONE" in title and (m := re.search(r"(\d{4})年(\d+)月\d+—(\d+)日", body)):
            yield "event_end", date(*map(int, m.groups())), m[0]
    if source == "chinawriter" and (
        m := re.search(r"征诗时间\s*\d{4}年\d+月\d+日至(\d{4})年(\d+)月(\d+)日", body)
    ):
        yield "submission_deadline", date(*map(int, m.groups())), m[0]
    if source == "drivendata":
        if m := re.search(
            r"Final proposal deadline [–-] (\w+ \d+, \d{4} at \d+:\d+ [ap]\.m\.) UTC", body, re.I
        ):
            yield (
                "submission_deadline",
                datetime.strptime(m[1].replace(".", ""), "%B %d, %Y at %I:%M %p").replace(
                    tzinfo=UTC
                ),
                m[0],
            )
        elif re.search(r"practice competition", body, re.I) and (
            m := re.fullmatch(r"-1(20\d{6})", hints.get("practice", ""))
        ):
            yield "submission_deadline", datetime.strptime(m[1], "%Y%m%d").date(), m[0]


def audience(body):
    if specific := re.search(
        r"承办单位资质\s*1[.]应为国内[^。]{1,130}。|具有3年以上高级会员会龄[\s\S]{1,380}?院士不受会龄和会员级别限制",
        body,
    ):
        return specific
    return re.search(
        r"广大作家、文学爱好者及社会各界朋友|面向全国老、中、青作家与热心读者|各专业分会、专家委员会、单位会员,各有关高校、科研院所、企事业单位|各分支机构、会员单位,各有关单位|原则上会龄满2年[^\n。]{1,100}|具有3年以上高级会员会龄[^\n。]{1,90}|北大前沿科技项目",
        body,
    )
