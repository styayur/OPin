"""Receipt binding for retained public projections."""

from datetime import datetime

from crawler.programmes import GUIDES
from crawler.receipts import fingerprint, provenance


def feed_audit(key, receipt, policy):
    """Rows remain in the adjacent whitelisted projection. Bind it, including ordering."""
    from crawler import details, summer, tokyo
    from tools.nexus import from_row, uid

    pages = []
    for page in receipt["pages"]:
        records, rejected = [], []
        for n, raw in enumerate(page["rows"]):
            base = {"row": n, "digest": fingerprint(raw)}
            if key == tokyo.SOURCE:
                records.append(
                    base
                    | {"id": tokyo.TARGET, "precision": {"deadline": "instant", "opens": "date"}}
                )
                continue
            if key == summer.WHOI:
                records.append(
                    base
                    | (
                        {"id": "whoi-ssf-2027", "precision": {"deadline": "instant"}}
                        if page["url"] == summer.BASE
                        else {"guide": key}
                    )
                )
                continue
            if key == details.KAUST:
                if page["url"] == details.KAUST_GUIDE:
                    records.append(base | {"guide": key})
                else:
                    records.append(base | {"id": uid(key, raw["url"]), "precision": {}})
                continue
            if key in (set(GUIDES) - {"mozilla-2027"}) | {"erasmus-guide"}:
                records.append(base | {"guide": key})
                continue
            try:
                row = from_row(key, raw, page, datetime.fromisoformat(receipt["attempted"]))
                if row is None:
                    raise ValueError("No projected opportunity")
            except (
                ValueError,
                KeyError,
                IndexError,
                TypeError,
                AttributeError,
                OverflowError,
            ) as exc:
                rejected.append(base | {"reason": type(exc).__name__})
                continue
            precision = {
                name: "date" if len(date) == 10 else "instant"
                for name in ("opens", "deadline")
                if (date := getattr(row, name))
            }
            records.append(base | {"id": row.id, "precision": precision})
        pages.append(dict(records=records, rejected=rejected, malformed=page.get("malformed", 0)))
    return dict(
        version=1,
        **provenance(),
        policy=policy,
        pages=pages,
        pagination="failed"
        if receipt.get("error")
        else ("complete" if receipt["complete"] else "bounded"),
        digest=fingerprint(receipt["pages"]),
    )


def check_audit(receipt, policy):
    audit = receipt.get("audit")
    if audit is None:  # frozen receipts predate Empiria
        if "responses" in receipt:
            raise ValueError("Missing ledger")
        return
    if (
        audit.get("version") != 1
        or not audit.get("parser")
        or not audit.get("build")
        or audit.get("policy") != policy
        or audit.get("digest") != fingerprint(receipt["pages"])
        or len(audit["pages"]) != len(receipt["pages"])
        or audit["pagination"] != ("complete" if receipt["complete"] else "bounded")
    ):
        raise ValueError("Invalid collection ledger")
    for page, index in zip(receipt["pages"], audit["pages"], strict=True):
        entries = sorted(index["records"] + index["rejected"], key=lambda x: x["row"])
        if (
            len(entries) != len(page["rows"])
            or any(
                row["row"] != i or row["digest"] != fingerprint(page["rows"][i])
                for i, row in enumerate(entries)
            )
            or datetime.fromisoformat(page["requested"]) > datetime.fromisoformat(page["observed"])
            or page["status"] != 200
        ):
            raise ValueError("Invalid row receipt")
