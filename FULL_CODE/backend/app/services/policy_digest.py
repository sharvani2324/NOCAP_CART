"""Customer-facing digest of the OFFICIAL store policy (data/policy.md).

Separation of concerns
----------------------
* The complete official policy stays loaded in ``PolicyIndex`` (backend only) and is what
  retrieval, citation validation and the evidence panel use.
* This module only controls PRESENTATION: a short summary + key conditions per subsection,
  grouped into customer-friendly topics.
* Nothing here adds a rule. Every figure (days, amounts, hours, section references) must also
  appear in the official wording of the same subsection - ``verify_digest`` enforces that, and
  a unit test runs it against the real policy.md.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple


@dataclass(frozen=True)
class DigestEntry:
    summary: str
    points: Tuple[str, ...] = ()
    important: Tuple[str, ...] = ()


# One entry per official subsection (30). Wording is a faithful condensation of policy.md.
DIGEST: Dict[str, DigestEntry] = {
    # ---- 1. Returns and Refunds
    "1.1": DigestEntry(
        "Most products can be returned within 30 days of delivery.",
        (
            "The 30 days are counted from the delivery date shown in your order details.",
            "Exceptions are listed under Non-returnable Items (Section 6).",
        ),
    ),
    "1.2": DigestEntry(
        "Returns are free, with no restocking fee.",
        (
            "Doorstep pickup is arranged at no cost.",
            "You do not need to ship the item back yourself.",
        ),
    ),
    "1.3": DigestEntry(
        "Returned items must be unused and unwashed.",
        (
            "Keep the original tags, labels and packaging.",
            "Include any accessories or free gifts that came with the item.",
            "Footwear must be returned in its original shoebox.",
        ),
        ("Items must be unused and unwashed, with tags and packaging.",),
    ),
    "1.4": DigestEntry(
        "Start a return from My Orders.",
        (
            "Choose the item and select a return reason.",
            "Pickup is usually scheduled within 2 business days.",
        ),
    ),
    "1.5": DigestEntry(
        "The refund starts after the returned item passes a quality check.",
        (
            "The refund is usually initiated within 2 business days of pickup.",
            "Prepaid orders: refunded to the original payment method; the money usually reflects within 5–7 business days.",
            "Cash on Delivery (COD) orders: refunded to a bank account or UPI ID that you provide, or as Saffron store credit if you prefer.",
        ),
    ),
    "1.6": DigestEntry(
        "Apparel and footwear can be exchanged for a different size or colour.",
        (
            "The exchange must be for the same product, within the same 30-day window.",
            "Exchanges are subject to stock.",
            "If the size or colour you want is not available, you get a full refund instead.",
        ),
    ),
    "1.7": DigestEntry(
        "Damaged, defective or wrong items are replaced or fully refunded.",
        (
            "Raise a return within the 30-day window.",
            "We will replace it (subject to stock) or give a full refund.",
            "We may ask for photos.",
        ),
    ),
    # ---- 2. Shipping and Delivery
    "2.1": DigestEntry(
        "Delivery is free on orders of ₹499 or more.",
        ("Orders below ₹499 have a delivery charge of ₹49.",),
    ),
    "2.2": DigestEntry(
        "Delivery time depends on your location.",
        (
            "Metro cities: usually 2–4 business days after the order is placed.",
            "Other locations: usually 4–7 business days.",
            "The estimated delivery date is shown at checkout.",
        ),
    ),
    "2.3": DigestEntry(
        "We deliver only within India.",
        (
            "Delivery is to serviceable PIN codes (checked at checkout).",
            "We do not ship internationally.",
        ),
        ("No international shipping.",),
    ),
    "2.4": DigestEntry(
        "A tracking link is sent once your order is dispatched.",
        ("It is sent by SMS and email.",),
    ),
    "2.5": DigestEntry(
        "Out-of-stock products cannot be ordered.",
        (
            "There are no pre-orders or back-orders.",
            "Low stock means only a few units are left.",
            "Stock shown is as of the catalogue snapshot.",
        ),
        ("No pre-orders or back-orders.",),
    ),
    # ---- 3. Warranty
    "3.1": DigestEntry(
        "A product has a brand warranty only if its catalogue entry lists a warranty period.",
        (
            "The warranty runs for that many months from the date of delivery.",
            "It covers most small appliances, electronics accessories and personal-care devices (trimmers, hair dryers, hair straighteners), and some cookware, luggage and calculators.",
            "If no warranty period is listed, the product has no brand warranty, but it is still covered by the 30-day return policy (Section 1).",
        ),
        ("No warranty period listed = no brand warranty.",),
    ),
    "3.2": DigestEntry(
        "The warranty covers manufacturing defects that appear under normal household use.",
        (
            "The brand's service partner will repair the product.",
            "If a repair is not possible, it is replaced.",
        ),
    ),
    "3.3": DigestEntry(
        "The warranty does not cover:",
        (
            "Physical damage.",
            "Liquid damage.",
            "Misuse.",
            "Unauthorised repairs.",
            "Normal wear and tear.",
            "Consumable parts such as gaskets, filters and batteries.",
        ),
    ),
    "3.4": DigestEntry(
        "To claim, contact Saffron customer support (Section 8).",
        (
            "Share your order number and a short description or photos of the problem.",
            "We coordinate with the brand's service partner.",
            "Keep the invoice that was emailed to you.",
        ),
    ),
    # ---- 4. Payments
    "4.1": DigestEntry(
        "You can pay by UPI, cards, net banking, mobile wallets or Cash on Delivery.",
        (
            "UPI.",
            "Credit cards and debit cards.",
            "Net banking.",
            "Popular mobile wallets.",
            "Cash on Delivery (COD).",
        ),
    ),
    "4.2": DigestEntry(
        "Cash on Delivery is available for orders up to ₹10,000 in total value.",
        (
            "Available at serviceable PIN codes.",
            "There is no extra fee for COD.",
            "You can pay the delivery partner in cash or by UPI.",
        ),
        ("COD limit: ₹10,000 total order value.",),
    ),
    "4.3": DigestEntry(
        "If money is debited but the order is not placed, it is reversed automatically.",
        (
            "It is reversed to the original payment method.",
            "This is usually within 5–7 business days.",
        ),
    ),
    # ---- 5. Cancellations
    "5.1": DigestEntry(
        "You can cancel free of charge any time before the order is dispatched.",
        (
            "Cancel from My Orders.",
            "Prepaid orders get a full refund as per Section 1.5.",
        ),
    ),
    "5.2": DigestEntry(
        "Once an order has been dispatched, it cannot be cancelled.",
        (
            "You can refuse the delivery.",
            "Or return the item after delivery as per Section 1.",
        ),
        ("Cannot be cancelled after dispatch.",),
    ),
    # ---- 6. Non-returnable Items
    "6.1": DigestEntry(
        "Beauty and personal care products cannot be returned once the seal is opened.",
        (
            "Applies to face wash, shampoo, hair oil, body lotion, sunscreen, lip balm, deodorants and perfumes.",
            "Unopened, sealed items can be returned within 30 days.",
            "Damaged, defective or wrong items are always covered by Section 1.7.",
        ),
        ("Not returnable once the seal is opened.",),
    ),
    "6.2": DigestEntry(
        "Wired earphones and wireless earbuds cannot be returned once the hygiene seal is broken.",
        ("Exception: the item is damaged, defective or wrong (Section 1.7).",),
        ("Not returnable once the hygiene seal is broken.",),
    ),
    "6.3": DigestEntry(
        "Beard trimmers cannot be returned once used.",
        ("Exception: the item is damaged, defective or wrong (Section 1.7).",),
        ("Not returnable once used.",),
    ),
    # ---- 7. Prices and Offers
    "7.1": DigestEntry(
        "The price shown is the selling price, inclusive of GST.",
        (
            "The MRP is shown for reference.",
            "The discount is the difference between the MRP and the selling price.",
        ),
    ),
    "7.2": DigestEntry(
        "Prices can change.",
        (
            "The price at the moment you place the order is the price you pay.",
            "Catalogue prices are current as of the snapshot date, 1 October 2026.",
        ),
    ),
    "7.3": DigestEntry(
        "Only one coupon can be used per order.",
        (
            "Coupons cannot be combined.",
            "Coupons cannot be applied to delivery charges.",
        ),
    ),
    "7.4": DigestEntry("We do not match prices from other websites or stores."),
    "7.5": DigestEntry(
        "Items bought at a discount or in a sale have the same return policy (Section 1) and warranty (Section 3) as full-price items.",
    ),
    # ---- 8. Customer Support
    "8.1": DigestEntry(
        "Reach Saffron support by chat, email or phone.",
        (
            "Chat on saffronretail.example.",
            "Email: support@saffronretail.example.",
            "Call: +91-90000-12345.",
            "Hours: 9 AM to 9 PM IST, all days.",
        ),
    ),
}

# Point-level focus: when the question clearly targets one branch of a subsection,
# show only that branch (+ the shared point 0). Anything not matched shows every point.
FOCUS: Dict[str, List[Tuple[re.Pattern[str], List[int]]]] = {
    "1.5": [
        (re.compile(r"\bcod\b|cash\s*on\s*delivery", re.I), [0, 2]),
        (re.compile(r"\bprepaid\b|\bcard\b|\bupi\b|\bonline\b|original\s*payment", re.I), [0, 1]),
    ],
}

# Customer-friendly topics -> official subsections (each subsection appears exactly once).
CATEGORIES: List[Dict[str, Any]] = [
    {
        "id": "returns_refunds",
        "name": "Returns & Refunds",
        "description": "How to return an item and get your money back.",
        "section_ids": ["1.2", "1.4", "1.5", "1.7"],
    },
    {
        "id": "return_eligibility",
        "name": "Return Eligibility & Window",
        "description": "Time limit, item condition and exchanges.",
        "section_ids": ["1.1", "1.3", "1.6"],
    },
    {
        "id": "shipping_delivery",
        "name": "Shipping & Delivery",
        "description": "Delivery times, where we deliver, tracking and stock.",
        "section_ids": ["2.2", "2.3", "2.4", "2.5"],
    },
    {
        "id": "shipping_charges",
        "name": "Shipping Charges & Free Delivery",
        "description": "When delivery is free and when a charge applies.",
        "section_ids": ["2.1"],
    },
    {
        "id": "warranty",
        "name": "Warranty",
        "description": "Which products have a warranty, what it covers and how to claim.",
        "section_ids": ["3.1", "3.2", "3.3", "3.4"],
    },
    {
        "id": "payments",
        "name": "Payments & Payment Methods",
        "description": "Accepted payment methods, COD limit and failed payments.",
        "section_ids": ["4.1", "4.2", "4.3"],
    },
    {
        "id": "cancellation",
        "name": "Order Cancellation",
        "description": "Cancelling before and after dispatch.",
        "section_ids": ["5.1", "5.2"],
    },
    {
        "id": "non_returnable",
        "name": "Non-returnable Products",
        "description": "Items that cannot be returned once opened or used.",
        "section_ids": ["6.1", "6.2", "6.3"],
    },
    {
        "id": "prices_offers",
        "name": "Prices & Offers",
        "description": "Selling price, MRP, GST, coupons and sale items.",
        "section_ids": ["7.1", "7.2", "7.3", "7.4", "7.5"],
    },
    {
        "id": "support",
        "name": "Customer Support",
        "description": "How to reach Saffron support.",
        "section_ids": ["8.1"],
    },
]

SECTION_CATEGORY: Dict[str, Tuple[str, str]] = {
    sid: (cat["id"], cat["name"]) for cat in CATEGORIES for sid in cat["section_ids"]
}

_NUM_RE = re.compile(r"\d+(?:[.,]\d+)*")


def clean_official_text(content: str) -> str:
    """Official wording with only markdown bold markers and heading lines removed."""
    lines = [ln for ln in (content or "").splitlines() if not ln.lstrip().startswith("#")]
    return " ".join(" ".join(lines).replace("**", "").split()).strip()


def select_points(section_id: str, entry: DigestEntry, query: Optional[str]) -> List[str]:
    points = list(entry.points)
    if query:
        for rx, idxs in FOCUS.get(section_id, []):
            if rx.search(query):
                picked = [points[i] for i in idxs if i < len(points)]
                if picked:
                    return picked
    return points


def render_section(rec: Dict[str, Any], query: Optional[str] = None) -> Dict[str, Any]:
    """Presentation dict for one official subsection record (works for CSV/MD and DB rows)."""
    sid = rec["section_id"]
    entry = DIGEST.get(sid)
    cat_id, cat_name = SECTION_CATEGORY.get(sid, (None, None))
    return {
        "section_id": sid,
        "parent_section_id": rec.get("parent_section_id"),
        "section_name": rec.get("section_name", ""),
        "subsection_name": rec.get("subsection_name"),
        "content": rec.get("content", ""),
        "source_reference": rec.get("source_reference", "data/policy.md"),
        "official_text": clean_official_text(rec.get("content", "")),
        "summary": entry.summary if entry else None,
        "key_points": select_points(sid, entry, query) if entry else [],
        "important": list(entry.important) if entry else [],
        "category_id": cat_id,
        "category_name": cat_name,
    }


def build_categories(subsections: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    by_id = {r["section_id"]: r for r in subsections}
    out: List[Dict[str, Any]] = []
    covered = set()
    for cat in CATEGORIES:
        secs = [render_section(by_id[sid]) for sid in cat["section_ids"] if sid in by_id]
        covered.update(s["section_id"] for s in secs)
        if secs:
            out.append(
                {"id": cat["id"], "name": cat["name"], "description": cat["description"], "sections": secs}
            )
    # Any official subsection not in the curated topics (e.g. a future policy edit) is still shown.
    extra = [render_section(r) for r in subsections if r["section_id"] not in covered]
    if extra:
        out.append(
            {
                "id": "other",
                "name": "Other Policy Information",
                "description": "Additional official policy clauses.",
                "sections": extra,
            }
        )
    return out


def verify_digest(subsections: Sequence[Dict[str, Any]]) -> List[str]:
    """Return a list of problems (empty = digest is consistent with the official policy)."""
    problems: List[str] = []
    official = {r["section_id"]: clean_official_text(r.get("content", "")) for r in subsections}

    missing = sorted(set(official) - set(DIGEST))
    unknown = sorted(set(DIGEST) - set(official))
    if missing:
        problems.append(f"official subsections without digest entry: {missing}")
    if unknown:
        problems.append(f"digest entries for non-existent subsections: {unknown}")

    cat_ids = [sid for c in CATEGORIES for sid in c["section_ids"]]
    dupes = sorted({s for s in cat_ids if cat_ids.count(s) > 1})
    if dupes:
        problems.append(f"subsections listed in more than one topic: {dupes}")
    uncategorised = sorted(set(DIGEST) - set(cat_ids))
    if uncategorised:
        problems.append(f"digest entries not assigned to a topic: {uncategorised}")

    for sid, entry in DIGEST.items():
        if sid not in official:
            continue
        official_nums = set(_NUM_RE.findall(official[sid]))
        shown = " ".join([entry.summary, *entry.points, *entry.important])
        for token in _NUM_RE.findall(shown):
            if token not in official_nums:
                problems.append(f"{sid}: figure '{token}' is not in the official wording")
    return problems
