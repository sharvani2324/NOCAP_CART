"""Grounded Policy Query & Gap Detection Service."""
from __future__ import annotations

import re
import time
from typing import Dict, List, Optional, Tuple

from sklearn.feature_extraction.text import TfidfVectorizer

from app.retrieval.multilingual import normalize_multilingual_query
from app.retrieval.policy_loader import PolicyIndex
from app.schemas import PolicyQueryResponse, PolicySectionOut
from app.services.policy_digest import build_categories, render_section


# Topics explicitly NOT covered in Saffron Retail Group's policy.md -> must refuse honestly
POLICY_GAP_PATTERNS: List[Tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bsaffron\s*coins?\b|\bloyalty\s*points?\b|\breward\s*points?\b|\bcashback\s*points?\b", re.I),
     "loyalty points / Saffron coins"),
    (re.compile(r"\bemi\b|\binstallments?\b|\bno[- ]cost\s*emi\b", re.I),
     "EMI / instalment plans"),
    (re.compile(r"\b(?:crypto(?:currency)?|bitcoin|ethereum|paypal|apple\s*pay|bnpl|buy\s*now\s*pay\s*later|postpaid\s*pay\s*later|cheque|demand\s*draft|sodexo|meal\s*vouchers?)\b", re.I),
     "that payment method"),
    (re.compile(r"\b(?:extended\s*warranty|lifetime\s*warranty|warranty\s*extension|accidental\s*damage\s*(?:warranty|cover|protection)|international\s*warranty)\b", re.I),
     "extended, lifetime, or accidental warranty coverage"),
    (re.compile(r"\bgift\s*wrap|\bgift\s*message|\bgift\s*pack", re.I),
     "gift wrapping"),
    (re.compile(r"\b(?:store\s+kahan|offline\s+store|physical\s+store|showroom|dukaan|branch|store\s+address|store\s+in\s+[a-z]+)\b|\b[a-z]+\s+me\s+(?:saffron\s+ka\s+)?store\b", re.I),
     "physical store locations"),
    (re.compile(r"\bsame[- ]day\b|\bone[- ]day\s*delivery\b|\bexpress\s*delivery\b|\bmidnight\s*delivery\b", re.I),
     "express / same-day delivery"),
    (re.compile(r"\bbulk\s*(?:order|discount)\b|\bcorporate\s*(?:order|discount)\b|\bwholesale\b", re.I),
     "bulk / corporate order discounts"),
]

NOT_SPECIFIED = "This is not specified in the official policy."

# Ordered deterministic policy section routing rules matching policy.md 1.1..8.1
POLICY_SECTION_RULES: List[Tuple[re.Pattern[str], List[str]]] = [
    # Non-returnable items (Section 6)
    (re.compile(r"\b(?:seal\s*(?:khol|open|broken|tut)|hygiene\s*seal|khol\s*ke\s*use|used\s*(?:shampoo|facewash|lotion|sunscreen|perfume|earbud|earphone|trimmer))\b", re.I), []),  # sub-routed dynamically
    (re.compile(r"\b(?:beauty|face\s*wash|facewash|shampoo|hair\s*oil|body\s*lotion|sunscreen|lip\s*balm|deodorant|perfume)\b.*\b(?:returns?|wapas|exchange|open(?:ed)?|seal)\b|\b(?:returns?|wapas|open(?:ed)?)\b.*\b(?:shampoo|face\s*wash|facewash|lotion|sunscreen|lip\s*balm|perfume|deodorant)\b", re.I), ["6.1"]),
    (re.compile(r"\b(?:earbuds?|earphones?|in[- ]ear)\b.*\b(?:returns?|wapas|seal|used|open(?:ed)?)\b|\b(?:returns?|wapas|seal|used)\b.*\b(?:earbuds?|earphones?)\b", re.I), ["6.2"]),
    (re.compile(r"\b(?:trimmer|trimmers)\b.*\b(?:returns?|wapas|used?|open(?:ed)?)\b|\b(?:returns?|wapas|used?)\b.*\b(?:trimmer|trimmers)\b", re.I), ["6.3"]),

    # Sale & discounted item return/warranty (7.5)
    (re.compile(r"\b(?:sale|discount(?:ed)?)\b.*\b(?:returns?|wapas|exchanges?|warranty)\b|\b(?:returns?|wapas|warranty)\b.*\b(?:sale|discount(?:ed)?)\b", re.I), ["7.5"]),

    # Cancellations (5.1, 5.2)
    (re.compile(r"\b(?:ship\s*ho\s*gaya|dispatch(?:ed)?|already\s*shipped|after\s*dispatch)\b.*\bcancel\w*\b|\bcancel\w*\b.*\b(?:ship\s*ho\s*gaya|dispatch(?:ed)?|after\s*dispatch)\b", re.I), ["5.2"]),
    (re.compile(r"\b(?:before\s*(?:it\s*)?(?:ships?|dispatch(?:ed)?|shipping))\b.*\bcancel\w*\b|\bcancel\w*\b.*\b(?:before\s*(?:it\s*)?(?:ships?|dispatch(?:ed)?|shipping))\b", re.I), ["5.1"]),
    (re.compile(r"(?<!noise\s)\bcancel(?:lation|ling|led|ed)?\b", re.I), ["5.1", "5.2"]),

    # Damaged/defective/wrong (1.7) & warranty claim (3.4)
    (re.compile(r"\bwarranty\s*claim\b|\bkharab\s*ho\s*gaya\b.*\bwarranty\b|\bclaim\s*(?:a\s*)?warranty\b|\bhow\s*to\s*claim\b", re.I), ["3.4"]),
    (re.compile(r"\bwarranty\b.*\b(?:not\s*cover|exclude|physical|liquid|water\s*damage|misuse|consumable)\b", re.I), ["3.3"]),
    (re.compile(r"\bwarranty\b.*\bcover\b|\bwhat\s*does\s*(?:the\s*)?warranty\b", re.I), ["3.2"]),
    (re.compile(r"\b(?:damaged|defective|wrong\s*item|broken\s*on\s*arrival|kharab\s*aaya)\b", re.I), ["1.7"]),

    # Returns & refunds & exchanges (1.1..1.6)
    (re.compile(r"\brestocking\s*fee\b|\bfree\s*returns?\b|\breturns?\s*(?:are\s+|is\s+)?free\b|\bis\s*return\s*free\b|\bpickup\s*fee\b|\breturn\s*pe\s*(?:charge|fee)\b|\b(?:any\s+)?(?:fee|cost|charge)\s*(?:for|on)\s*returns?\b", re.I), ["1.2"]),
    (re.compile(r"\bexchanges?\b|\bsize\s*(?:chota|bada|galat|different)\b.*\b(?:change|exchange|return)\b", re.I), ["1.6"]),
    (re.compile(r"\b(?:refunds?|refunded|paise\s*kab|money\s*back|get\s*my\s*money|wapas\s*aayenge|cod\s*.*refunds?|refunds?\s*.*cod)\b", re.I), ["1.5"]),
    (re.compile(r"\b(?:how\s*(?:to|do\s*i)\s*(?:start|initiate)\s*(?:a\s*)?return|return\s*kaise\s*kar\w*|schedule\s*pickup)\b", re.I), ["1.4", "1.1"]),
    (re.compile(r"\b(?:return\s*condition|condition.*return(?:ed)?|return(?:ed)?.*condition|tags|shoebox|original\s*packaging|unused|unwashed)\b", re.I), ["1.3"]),
    (re.compile(r"\b(?:return\s*(?:window|period|duration|policy)|how\s*(?:many\s*days|long).*return|kitne\s*din.*return|return.*kitne\s*din|return.*after\s*\d+\s*days|return\s*ho\s*jayega|return\s*kar\s*sakte|return\s*(?:something|an?\s*item|it|them|product)?\s*if\s*i\s*don.?t\s*like|can\s*i\s*return)\b", re.I), ["1.1"]),

    # Shipping & delivery (2.1..2.5)
    (re.compile(r"\b(?:delivery\s*charge|shipping\s*charge|free\s*delivery|free\s*shipping|delivery\s*(?:is\s+)?free|is\s*delivery\s*free|delivery\s*fee|how\s*much.*free\s*delivery)\b", re.I), ["2.1"]),
    (re.compile(r"\b(?:international\w*|outside\s*india|dubai|usa|uk|abroad|foreign|deliver\s*karte\s*ho|where\s*do\s*you\s*deliver|serviceable\s*pin)\b", re.I), ["2.3"]),
    (re.compile(r"\b(?:pre[- ]?orders?|back[- ]?orders?|out\s*of\s*stock\s*wala\s*item\s*order|(?:what\s*does|meaning\s*of)\s*(?:low|out\s*of)\s*stock|low\s*stock\s*mean|order\s*(?:an?\s*)?out\s*of\s*stock)\b", re.I), ["2.5"]),
    (re.compile(r"\b(?:track(?:ing)?\s*(?:order|link|sms)|dispatch\s*sms)\b", re.I), ["2.4"]),
    (re.compile(r"\b(?:delivery\s*time\w*|how\s*(?:long|many\s*days).*deliver\w*|deliver\w*.*(?:how\s*many\s*days|days|take)|kitne\s*din\s*me\s*(?:deliver|milega|aayega)|metro\s*cities|shipping\s*time\w*)\b", re.I), ["2.2"]),

    # Warranty (general)
    (re.compile(r"\b(?:what\s*(?:is|does)\s*(?:the\s*)?warranty|every\s*product\s*(?:have|has|carry|carries)\s*(?:a\s*)?warranty|which\s*products\s*(?:have|carry)\s*(?:a\s*)?warranty|warranty\s*policy)\b", re.I), ["3.1"]),

    # Payments (4.1..4.3)
    (re.compile(r"\b(?:failed\s*payments?|money\s*(?:got\s*)?(?:debited|deducted)|payment\s*(?:got\s*)?(?:deducted|debited|failed)|amount\s*(?:got\s*)?(?:cut|deducted|debited)|order\s*failed.*(?:money|payment|refund|debited|deducted))\b", re.I), ["4.3"]),
    (re.compile(r"\b(?:cod|cash\s*on\s*delivery)\b", re.I), ["4.2"]),
    (re.compile(r"\b(?:payment\s*methods?|how\s*can\s*i\s*pay|upi|credit\s*cards?|debit\s*cards?|net\s*banking|(?:mobile|digital|online)\s*wallets?|e-?wallets?|wallets?\s*(?:accepted|payment))\b", re.I), ["4.1"]),

    # Prices & offers (7.1..7.5)
    (re.compile(r"\bgst\b|\btax\b", re.I), ["7.1"]),
    (re.compile(r"\bcoupons?\b|\bpromo\s*codes?\b", re.I), ["7.3"]),
    (re.compile(r"\bprice\s*match\w*|\bamazon\b.*\b(?:cheaper|sasti)\b|\bflipkart\b.*\b(?:cheaper|sasti)\b", re.I), ["7.4"]),
    (re.compile(r"\bprice\s*changes?\b", re.I), ["7.2"]),

    # Support (8.1)
    (re.compile(r"\b(?:customer\s*support|customer\s*care|helpline|contact\s*(?:us|support|customer|number)|support\s*(?:email|number|timing|hours)|call\s*center|support\s*timing)\b", re.I), ["8.1"]),
]


class PolicyService:
    """Retrieves exact policy sections dynamically using rules + TF-IDF over official policy.md."""

    def __init__(self, policy_index: PolicyIndex):
        self.policy_index = policy_index
        sub_docs = [
            f"{r['section_name']} {r.get('subsection_name') or ''} {r['content']}".lower()
            for r in policy_index.subsections
        ]
        self._word_vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)
        self._char_vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
        self._word_mat = self._word_vec.fit_transform(sub_docs) if sub_docs else None
        self._char_mat = self._char_vec.fit_transform(sub_docs) if sub_docs else None

    @staticmethod
    def is_policy_gap(query: str) -> Optional[str]:
        norm_q = normalize_multilingual_query(query)
        for rx, reason in POLICY_GAP_PATTERNS:
            if rx.search(norm_q):
                return reason
        return None

    @staticmethod
    def is_policy_question(query: str, has_specific_product_brand: bool = False) -> bool:
        """Determine if query is fundamentally about store policy rather than product lookup."""
        norm_q = normalize_multilingual_query(query)
        if PolicyService.is_policy_gap(norm_q):
            return True
        if re.search(r"\bnoise\s+cancellation\b", norm_q, re.I) and not re.search(r"\b(?:order|dispatch|ship)\b", norm_q, re.I):
            return False
        if has_specific_product_brand:
            if re.search(
                r"\b(?:returns?|returned|refunds?|refunded|exchanges?|cancel\w*|restocking|warranty\s*claim|cod|cash\s*on\s*delivery|gst|coupons?|price\s*match\w*|ship\w*|deliver\w*)\b",
                norm_q,
                re.I,
            ):
                return True
            return False
        for rx, _ in POLICY_SECTION_RULES:
            if rx.search(norm_q):
                return True
        if re.search(
            r"\b(?:policy|returns?|returned|refunds?|refunded|money\s*back|exchanges?|delivery|shipping|cancel\w*|cod|cash\s*on\s*delivery|gst|coupons?|price\s*match\w*|pre[- ]?orders?|back[- ]?orders?|low\s*stock|support|warranty|payments?|paid|deducted|debited|damaged|defective|pin\s*codes?|track(?:ing)?)\b",
            norm_q,
            re.I,
        ):
            return True
        return False

    def match_sections(self, query: str, allow_fallback: bool = True) -> List[str]:
        """Route a question to official subsections using multilingual normalization + rules + TF-IDF."""
        low = normalize_multilingual_query(query).lower()
        matched: List[str] = []

        if re.search(r"\b(?:seal|hygiene|khol\s*ke\s*use|used)\b", low):
            if re.search(r"\b(?:earbud|earphone|headphone|in[- ]ear)\b", low):
                matched.append("6.2")
            if re.search(r"\btrimmer\b", low):
                matched.append("6.3")
            if re.search(r"\b(?:shampoo|face\s*wash|facewash|lotion|sunscreen|lip\s*balm|perfume|deodorant|hair\s*oil|beauty)\b", low):
                matched.append("6.1")

        # Collect all matching deterministic policy rules so multi-section questions
        # (e.g. "opened shampoo arrived damaged" -> 6.1 + 1.7) cite every applicable clause.
        specific_return_sections = {"1.2", "1.3", "1.4", "1.5", "1.6", "1.7", "6.1", "6.2", "6.3", "7.5"}
        for rx, secs in POLICY_SECTION_RULES:
            if not secs:
                continue
            if rx.search(low):
                for s in secs:
                    # Do not append generic 1.1 return-window if a specific return rule already matched
                    # unless the user explicitly asks about days/window/period/policy.
                    if s == "1.1" and any(m in specific_return_sections for m in matched):
                        if not re.search(r"\b(?:30\s*days|days|window|period|policy|after\s*\d+)\b", low):
                            continue
                    # Do not dilute explicit 5.2 after-dispatch or 5.1 before-dispatch with generic [5.1, 5.2]
                    if secs == ["5.1", "5.2"] and ("5.1" in matched or "5.2" in matched):
                        continue
                    # Do not append 1.5 just for "refund" inside "cancel before it ships and get a refund" unless asked how long refund takes
                    if s == "1.5" and ("5.1" in matched or "5.2" in matched) and not re.search(r"\b(?:how\s*long|days|timeline|cod|upi|bank|credit)\b", low):
                        continue
                    # Do not append 4.2 (COD limit/fee) when 1.5 (COD refund) already matched unless asking about COD limit/availability/fee
                    if s == "4.2" and "1.5" in matched and not re.search(r"\b(?:limit|maximum|max|up\s*to|fee|extra|charge|charges|available|accept|pay)\b", low):
                        continue
                    if s not in matched and s in self.policy_index.valid_section_ids:
                        matched.append(s)

        if matched:
            return matched[:4]

        if not allow_fallback:
            return []

        if re.search(r"\bwarranty\b", low):
            return ["3.1", "3.2"]

        if self._word_mat is None:
            return []

        # Hybrid TF-IDF semantic fallback across all 30 subsections
        qw = self._word_vec.transform([low])
        qc = self._char_vec.transform([low])
        sims = (0.7 * (self._word_mat @ qw.T).toarray().ravel()) + (0.3 * (self._char_mat @ qc.T).toarray().ravel())
        if len(sims) == 0:
            return []
        ranked_idx = sims.argsort()[::-1]
        best_sim = float(sims[ranked_idx[0]])
        if best_sim >= 0.16:
            picked = [self.policy_index.subsections[int(ranked_idx[0])]["section_id"]]
            for idx in ranked_idx[1:3]:
                sc = float(sims[int(idx)])
                if sc >= 0.15 and sc >= best_sim * 0.78:
                    picked.append(self.policy_index.subsections[int(idx)]["section_id"])
            return picked
        return []

    @staticmethod
    def _section_out(rec: Dict, query: Optional[str] = None) -> PolicySectionOut:
        return PolicySectionOut(**render_section(rec, query))

    def categories(self) -> List[Dict]:
        """Customer-facing topics (summaries + key conditions); full text stays in the index."""
        return build_categories(self.policy_index.subsections)

    @staticmethod
    def compose_answer(sections: List[PolicySectionOut]) -> str:
        """Short, readable answer built only from the digest of the retrieved subsections."""
        blocks: List[str] = []
        for s in sections:
            title = s.subsection_name or s.section_name
            if s.summary:
                lines = [f"{title} (Policy {s.section_id}): {s.summary}"]
                lines += [f"• {p}" for p in s.key_points]
            else:  # no curated digest for this clause -> show the official wording unchanged
                lines = [f"{title} (Policy {s.section_id}): {s.official_text}"]
            blocks.append("\n".join(lines))
        return "\n\n".join(blocks)

    def answer_policy(self, query: str) -> PolicyQueryResponse:
        t0 = time.perf_counter()
        gap = self.is_policy_gap(query)
        if gap:
            return PolicyQueryResponse(
                action="refuse",
                answer_text=(
                    f"{NOT_SPECIFIED} It does not specify {gap}, so I can't confirm it. "
                    "Please contact our customer support team for clarification."
                ),
                cited_policy_sections=[],
                sections=[],
                evidence_note=f"Policy gap: '{gap}' is not documented in the official policy.",
                latency_ms=round((time.perf_counter() - t0) * 1000, 2),
            )

        sec_ids = self.match_sections(query)
        if not sec_ids:
            return PolicyQueryResponse(
                action="refuse",
                answer_text=(
                    f"{NOT_SPECIFIED} I couldn't confirm this from our store policy. "
                    "Please contact our customer support team for clarification."
                ),
                cited_policy_sections=[],
                sections=[],
                evidence_note="No matching subsection found in the official policy.",
                latency_ms=round((time.perf_counter() - t0) * 1000, 2),
            )

        recs = self.policy_index.get_sections(sec_ids)
        out_secs = [self._section_out(r, query) for r in recs]
        return PolicyQueryResponse(
            action="answer",
            answer_text=self.compose_answer(out_secs),
            cited_policy_sections=sec_ids,
            sections=out_secs,
            evidence_note=f"Based on official policy section(s) {', '.join(sec_ids)} (policy.md).",
            latency_ms=round((time.perf_counter() - t0) * 1000, 2),
        )
