"""Extract the actual profile and rules, separately from benefits and application steps."""

import hashlib
import re


def section(main):
    def items(label):
        (heading,) = [
            node
            for node in main.select("h2,h3,h4,h5")
            if label in node.get_text(" ", strip=True).lower()
        ]
        listing = heading.find_next(["ul", "h2", "h3", "h4", "h5"])
        if not listing or listing.name != "ul":
            raise ValueError("Missing CERN conditions")
        return [
            re.sub(r"\s+([,.])", r"\1", " ".join(li.stripped_strings)).strip()
            for li in listing.select("li")
        ]

    profile = items("your profile")
    conditions = items("eligibility criteria")
    if not profile or len(conditions) != 4:
        raise ValueError("CERN profile or eligibility changed")
    lines = [" ".join(line.split()) for line in [profile[0], *conditions]]
    discipline, first, second, language, enrolment = lines
    digest = hashlib.sha256("\n".join(lines).encode()).hexdigest()
    discipline = re.sub(
        r"^You are currently (?:studying (?:in )?|pursuing a degree in )", "", discipline
    )
    if "full-time student" not in enrolment or "good knowledge of English" not in language:
        raise ValueError("Check CERN language and enrolment")
    if "national of a CERN Member State or Associate Member State" in first:
        excluded = re.search(r"cannot consider applications from (.+?) nationals,", first)
        if not excluded:
            raise ValueError("Check CERN nationality exclusions")
        nationality = "CERN Member or Associate Member nationality required. Currently excluded"
        note = f"{nationality} ({excluded[1]} nationals). "
        if "18 months" in second and "PhD students or holders are not eligible" in second:
            note += "At selection, 18+ months (3 semesters) in field. No PhD students or holders."
            quote = "18 months of your studies (3 semesters)"
        elif "Technical/Administrative diploma" in second:
            note += "Pursuing a technical/administrative diploma, bachelor’s or master’s."
            quote = "post-secondary education degree"
        else:
            raise ValueError("Check CERN education")
        note += " Full-time enrolment throughout. Good English or French."
        quote += " … " + excluded[1] + " nationals"
    elif "6 semesters" in first and "more than 3 months" in second:
        note = (
            "Bachelor’s or master’s, no PhD candidates. At least 6 full-time semesters in field "
            "by summer start. Full-time enrolment throughout. Good English. At most 3 months of "
            "prior CERN work under other status. No previous CERN Summer Student participation."
        )
        quote = "6 semesters (3 academic years) … more than 3 months … full-time student"
    else:
        raise ValueError("Check CERN criteria")
    return {
        "criteria": f"{discipline} {note}",
        "criteria_quote": quote,
        "criteria_hash": digest,
    }
