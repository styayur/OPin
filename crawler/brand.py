"""Single place where product identity is defined.

The working code name is *Opportunity Index*; it is not a final brand. Renaming
the product means editing this file only — no adapter, template or data value
hard-codes the name.
"""

from __future__ import annotations

from dataclasses import dataclass

from crawler import __version__

REPO_URL = "https://github.com/styayur/OPin"
CONTACT = "opportunity-index@proton.me"
# Where the public portal is served. Feeds need absolute links; the pages themselves
# use relative URLs so the site also works from a checkout or a different path.
SITE_URL = "https://styayur.github.io/OPin"


@dataclass(frozen=True, slots=True)
class Brand:
    code_name: str = "Opportunity Index"
    product_name: str = "Open Opportunity Index"
    short_name: str = "OpenOpportunityIndex"
    tagline: str = "Public calls, competitions and funding — with the evidence attached."
    version: str = __version__
    release_name: str = "Legibility"
    repo_url: str = REPO_URL
    contact: str = CONTACT
    license_id: str = "AGPL-3.0-only"
    base_path: str = "/"
    site_url: str = SITE_URL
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
        "siteUrl": brand.site_url,
        "language": brand.language,
    }


__all__ = ["BRAND", "Brand", "as_dict", "user_agent"]
