"""Single place where product identity is defined.

The working code name is *Opportunity Index*; it is not a final brand. Renaming
the product means editing this file (and the generated ``web/src/brand.json``)
only — no adapter, template or data value hard-codes the name.
"""

from __future__ import annotations

from dataclasses import dataclass

# Placeholder repository URL until the owner creates the public repository.
# Nothing in the crawler fetches this value; it exists for the User-Agent policy.
REPO_URL = "https://github.com/styayur/opportunity-index"
CONTACT = "opportunity-index@proton.me"


@dataclass(frozen=True, slots=True)
class Brand:
    code_name: str = "Opportunity Index"
    product_name: str = "Open Opportunity Index"
    short_name: str = "OpenOpportunityIndex"
    tagline: str = "Public calls, competitions and funding — with the evidence attached."
    version: str = "0.1.0"
    release_name: str = "Genesis"
    repo_url: str = REPO_URL
    contact: str = CONTACT
    license_id: str = "AGPL-3.0-only"
    base_path: str = "/"
    language: str = "zh-CN"


BRAND = Brand()


def user_agent(brand: Brand = BRAND) -> str:
    """Honest, identifiable UA. Never impersonates a browser."""
    return f"{brand.short_name}/{brand.version} (+{brand.repo_url}; {brand.contact})"


def as_dict(brand: Brand = BRAND) -> dict[str, str]:
    return {
        "codeName": brand.code_name,
        "productName": brand.product_name,
        "shortName": brand.short_name,
        "tagline": brand.tagline,
        "version": brand.version,
        "releaseName": brand.release_name,
        "repoUrl": brand.repo_url,
        "contact": brand.contact,
        "license": brand.license_id,
        "basePath": brand.base_path,
        "language": brand.language,
    }


__all__ = ["BRAND", "Brand", "as_dict", "user_agent"]
