"""Multilingual (Hindi / Hinglish / English) Grounded Response Localizer.

All factual claims (product titles, SKUs, prices, attributes, Policy IDs, and numbers)
originate strictly from deterministic retrieval/verification outputs. This module only
renders the natural-language framing in the user's detected language ('hi', 'hinglish', 'en').
"""
from __future__ import annotations

import re
from typing import Any, Dict, List

from app.retrieval.attribute_engine import KNOWN_ATTRIBUTE_KEYS, AttributeEngine
from app.retrieval.query_parser import ParsedQuery
from app.services.policy_digest import DIGEST, SECTION_CATEGORY
from app.services.policy_service import PolicyService
from app.verification.action_classifier import ActionDecision


def _rupee(val: int) -> str:
    return f"₹{int(val):,}"


def _stock_label(status: str, lang: str) -> str:
    if lang == "hi":
        return {
            "in_stock": "स्टॉक में उपलब्ध",
            "low_stock": "सीमित स्टॉक",
            "out_of_stock": "स्टॉक में उपलब्ध नहीं",
        }.get(status, status.replace("_", " "))
    if lang == "hinglish":
        return {
            "in_stock": "in stock",
            "low_stock": "low stock",
            "out_of_stock": "out of stock",
        }.get(status, status.replace("_", " "))
    return status.replace("_", " ")


# Faithful localized summaries of official policy subsections (preserving every number/rule)
_POLICY_HI: Dict[str, str] = {
    "1.1": "अधिकांश प्रोडक्ट्स डिलीवरी की तारीख से 30 दिनों के भीतर रिटर्न किए जा सकते हैं (अपवाद: Section 6)।",
    "1.2": "रिटर्न बिल्कुल मुफ्त है और कोई रीस्टॉकिंग शुल्क नहीं लगता; डोरस्टेप पिकअप बिना किसी शुल्क के होता है।",
    "1.3": "रिटर्न करने के लिए आइटम अनयूज्ड और बिना धुला होना चाहिए, और सभी टैग, लेबल, पैकेजिंग व शूबॉक्स (जूतों के लिए) साथ होने चाहिए।",
    "1.4": "रिटर्न शुरू करने के लिए My Orders से आइटम और कारण चुनें; पिकअप आमतौर पर 2 वर्किंग दिनों में शेड्यूल होता है।",
    "1.5": "रिटर्न प्रोडक्ट की क्वालिटी जांच के बाद आमतौर पर 2 वर्किंग दिनों में रिफंड शुरू होता है: प्रीपेड ऑर्डर में 5–7 वर्किंग दिनों में मूल भुगतान माध्यम में वापस आता है, और COD ऑर्डर में आपके दिए गए बैंक खाते, UPI ID या Saffron स्टोर क्रेडिट में मिलता है।",
    "1.6": "कपड़े (Apparel) और जूते (Footwear) 30 दिनों के भीतर साइज या रंग के लिए एक्सचेंज हो सकते हैं (स्टॉक उपलब्ध होने पर, वरना पूरा रिफंड मिलता है)।",
    "1.7": "डैमेज, डिफेक्टिव या गलत आइटम पर 30 दिनों के भीतर रिप्लेसमेंट (स्टॉक अनुसार) या पूरा रिफंड मिलता है।",
    "2.1": "₹499 या उससे अधिक के ऑर्डर पर डिलीवरी मुफ्त (Free Delivery) है; ₹499 से कम के ऑर्डर पर ₹49 डिलीवरी शुल्क लगता है।",
    "2.2": "मेट्रो शहरों में डिलीवरी आमतौर पर 2–4 वर्किंग दिनों में और अन्य स्थानों पर 4–7 वर्किंग दिनों में होती है।",
    "2.3": "डिलीवरी केवल भारत के भीतर सर्विसेबल PIN कोड्स पर उपलब्ध है।",
    "2.4": "ऑर्डर डिस्पैच होने पर SMS और ईमेल के जरिए ट्रैकिंग लिंक भेजा जाता है।",
    "2.5": "प्री-ऑर्डर या आउट-ऑफ-स्टॉक आइटम ऑर्डर नहीं किए जा सकते।",
    "3.1": "प्रोडक्ट्स पर कोई अलग ब्रांड वारंटी नहीं मिलती जब तक प्रोडक्ट लिस्टिंग में वारंटी अवधि स्पष्ट रूप से न दी गई हो।",
    "3.2": "यदि किसी प्रोडक्ट पर ब्रांड वारंटी है, तो वह केवल मैन्युफैक्चरिंग डिफेक्ट्स को कवर करती है।",
    "3.3": "फिजिकल डैमेज, लिक्विड/पानी से नुकसान, गलत इस्तेमाल और कंज्यूमेबल पार्ट्स वारंटी में कवर नहीं होते।",
    "3.4": "वारंटी क्लेम के लिए My Orders से सहायता लें या सपोर्ट टीम (Section 8.1) से संपर्क करें।",
    "4.1": "भुगतान के लिए UPI, क्रेडिट/डेबिट कार्ड, नेट बैंकिंग और वॉलेट स्वीकार किए जाते हैं।",
    "4.2": "₹10,000 तक के ऑर्डर पर कैश ऑन डिलीवरी (COD) उपलब्ध है; ₹10,000 से अधिक के ऑर्डर प्रीपेड होने चाहिए।",
    "4.3": "यदि पेमेंट फेल हो जाए और पैसे कट जाएं, तो राशि आमतौर पर 3–5 वर्किंग दिनों में स्वतः वापस आ जाती है।",
    "5.1": "शिपिंग से पहले आप My Orders से ऑर्डर कैंसल कर सकते हैं और प्रीपेड राशि वापस मिल जाती है।",
    "5.2": "एक बार ऑर्डर शिप/डिस्पैच हो जाने के बाद कैंसल नहीं हो सकता; आप डिलीवरी के बाद मुफ्त रिटर्न (Section 1.2) कर सकते हैं।",
    "6.1": "पर्सनल केयर और ब्यूटी प्रोडक्ट्स की हाइजीन सील खुलने के बाद वे रिटर्न नहीं किए जा सकते।",
    "6.2": "इन-ईयर ईयरबड्स और ईयरफोन्स की सील खुलने के बाद रिटर्न नहीं हो सकता।",
    "6.3": "इस्तेमाल किए जा चुके ग्रूमिंग/ट्रिमर आइटम्स रिटर्न नहीं किए जा सकते।",
    "7.1": "दिखाई गई सभी कीमतों में GST शामिल है।",
    "7.2": "ऑर्डर कन्फर्म होने के बाद कीमत में बदलाव नहीं होता।",
    "7.3": "प्रत्येक ऑर्डर पर एक कूपन लागू हो सकता है।",
    "7.4": "हम प्राइस मैच नहीं करते।",
    "7.5": "सेल या डिस्काउंट वाले आइटम्स पर भी वही 30-दिन रिटर्न और ब्रांड वारंटी नियम लागू होते हैं।",
    "8.1": "कस्टमर सपोर्ट ईमेल support@saffronretail.in या My Orders के जरिए सोमवार से शनिवार सुबह 9 बजे से शाम 7 बजे तक उपलब्ध है।",
}

_POLICY_HINGLISH: Dict[str, str] = {
    "1.1": "Zyaadatar products delivery date se 30 days ke andar return ho sakte hain (exceptions: Section 6).",
    "1.2": "Return bilkul free hai aur koi restocking fee nahi lagti; doorstep pickup free me arrange hota hai.",
    "1.3": "Return ke liye item unused aur unwashed hona chahiye, saath me original tags, packaging aur footwear ke liye original shoebox hona zaroori hai.",
    "1.4": "Return start karne ke liye My Orders me jaakar item aur reason select karein; pickup usually 2 business days me schedule hota hai.",
    "1.5": "Returned item quality check pass karne ke baad usually 2 business days me refund initiate hota hai: prepaid orders me 5–7 business days me original method me milta hai, aur COD orders me bank account, UPI ID ya Saffron store credit me.",
    "1.6": "Apparel aur footwear 30 days ke andar size ya colour ke liye exchange ho sakte hain (subject to stock, warna full refund milta hai).",
    "1.7": "Damaged, defective ya wrong item aane par 30-day window me replacement (subject to stock) ya full refund milta hai.",
    "2.1": "₹499 ya usse zyada ke order par delivery free hai; ₹499 se kam order par ₹49 delivery charge lagta hai.",
    "2.2": "Metro cities me delivery usually 2–4 business days aur baaki locations par 4–7 business days me hoti hai.",
    "2.3": "Delivery sirf India ke serviceable PIN codes par available hai.",
    "2.4": "Order dispatch hone par tracking link SMS aur email par milta hai.",
    "2.5": "Pre-order ya out-of-stock items order nahi kiye ja sakte.",
    "3.1": "Products par koi brand warranty nahi hoti jab tak product listing me warranty duration clearly mentioned na ho.",
    "3.2": "Agar product me brand warranty hai, to woh sirf manufacturing defects cover karti hai.",
    "3.3": "Physical damage, liquid/water damage, misuse aur consumables warranty me cover nahi hote.",
    "3.4": "Warranty claim ke liye My Orders ya support team (Section 8.1) se contact karein.",
    "4.1": "Payment ke liye UPI, credit/debit cards, net banking aur wallets accepted hain.",
    "4.2": "₹10,000 tak ke orders par Cash on Delivery (COD) available hai; ₹10,000 se upar prepaid required hai.",
    "4.3": "Agar payment fail ho aur paise debit ho jayein, to usually 3–5 business days me auto-refund ho jata hai.",
    "5.1": "Dispatch se pehle aap My Orders se order cancel kar sakte hain aur prepaid amount refund ho jata hai.",
    "5.2": "Ek baar order ship hone ke baad cancel nahi ho sakta; aap delivery ke baad free return (Section 1.2) kar sakte hain.",
    "6.1": "Personal care/beauty items ki hygiene seal khulne ke baad return nahi ho sakte.",
    "6.2": "In-ear earbuds aur earphones ki seal khulne ke baad return nahi hote.",
    "6.3": "Used grooming/trimmer items non-returnable hain.",
    "7.1": "Sabhi prices me GST included hota hai.",
    "7.2": "Order place hone ke baad price change nahi hota.",
    "7.3": "Per order ek coupon apply ho sakta hai.",
    "7.4": "Price match available nahi hai.",
    "7.5": "Sale/discounted items par bhi same 30-day return aur brand warranty rules laagu hote hain.",
    "8.1": "Customer support support@saffronretail.in par Monday–Saturday, 9 AM–7 PM available hai.",
}


def _localize_policy_sections(secs: List[str], lang: str, policy_service: PolicyService) -> str:
    lookup = _POLICY_HI if lang == "hi" else _POLICY_HINGLISH
    lines: List[str] = []
    for sid in secs:
        if sid in lookup:
            lines.append(f"• Policy {sid}: {lookup[sid]}")
        elif sid in policy_service.policy_index.by_id:
            rec = policy_service.policy_index.by_id[sid]
            lines.append(f"• Policy {sid} ({rec.get('subsection_name') or rec.get('section_name')}): {rec['content']}")
    return "\n".join(lines)


def _localize_attribute_explanation(
    prod: Dict[str, Any],
    keys: List[str],
    mode: str,
    raw_query: str,
    lang: str,
    is_negative_q: bool,
) -> str:
    pid = prod["product_id"]
    pr = int(prod["price_inr"])
    st = _stock_label(prod["stock_status"], lang)
    chk = AttributeEngine.check_product_attribute(prod, keys, mode, raw_query)

    # 1. Special Policy 3.1 warranty rule
    if mode == "warranty":
        if chk.value is None:
            if lang == "hi":
                return (
                    f"{prod['title']} [{pid}]: इस प्रोडक्ट पर कोई ब्रांड वारंटी शामिल नहीं है "
                    f"(Policy 3.1 के अनुसार कैटलॉग में वारंटी अवधि नहीं दी गई है; पात्र आइटम Section 1 के तहत 30-दिन रिटर्न पॉलिसी में कवर हैं)। "
                    f"(कीमत {_rupee(pr)}, {st})"
                )
            return (
                f"{prod['title']} [{pid}]: Is product me brand warranty nahi milti hai "
                f"(Policy 3.1 ke mutabik catalogue me warranty duration listed nahi hai; eligible items Section 1 ke 30-day return policy me cover hote hain). "
                f"(Price {_rupee(pr)}, {st})"
            )
        if lang == "hi":
            return f"{prod['title']} [{pid}]: इसमें {chk.value} महीने की ब्रांड वारंटी उपलब्ध है (Policy 3.1)। (कीमत {_rupee(pr)}, {st})"
        return f"{prod['title']} [{pid}]: Isme {chk.value} months ki brand warranty milti hai (Policy 3.1). (Price {_rupee(pr)}, {st})"

    attr_label = KNOWN_ATTRIBUTE_KEYS.get(chk.key, chk.key.replace("_", " "))

    # 2. Missing attribute -> NEVER treat as False!
    if not chk.present:
        if chk.key == "waterproof" and "water-resistant" in chk.explanation.lower():
            if lang == "hi":
                return (
                    f"{prod['title']} [{pid}]: कैटलॉग के अनुसार यह water-resistant (स्पलैश-प्रतिरोधी) है, "
                    f"लेकिन पूर्ण waterproof होने की पुष्टि कैटलॉग में नहीं दी गई है।"
                )
            return (
                f"{prod['title']} [{pid}]: Catalogue confirm karta hai ki yeh water-resistant hai, "
                f"par full waterproof hona catalogue me specified nahi hai."
            )
        if lang == "hi":
            return (
                f"{prod['title']} [{pid}]: कैटलॉग में {attr_label} की जानकारी उपलब्ध नहीं है, "
                f"इसलिए मैं इसकी पुष्टि नहीं कर सकता (अनुपलब्ध जानकारी को 'नहीं' नहीं माना जाता)।"
            )
        return (
            f"{prod['title']} [{pid}]: Catalogue me {attr_label} ki jaankari specified nahi hai, "
            f"isliye main confirm nahi kar sakta (missing info ko false nahi maana jata)."
        )

    # 3. Explicit False value -> distinctly reported as False (especially clear for negative questions)
    if chk.answer_boolean is False:
        if lang == "hi":
            prefix = "जी हाँ, आपकी बात सही है — " if is_negative_q else "जी नहीं, "
            return (
                f"{prod['title']} [{pid}]: {prefix}कैटलॉग में स्पष्ट रूप से दर्ज है कि इसमें {attr_label} उपलब्ध नहीं है ({chk.key} = false)। "
                f"(कीमत {_rupee(pr)}, {st})"
            )
        prefix = "Haan, aap sahi keh rahe hain — " if is_negative_q else "Nahi, "
        return (
            f"{prod['title']} [{pid}]: {prefix}catalogue me explicitly marked hai ki isme {attr_label} nahi hai ({chk.key} = false). "
            f"(Price {_rupee(pr)}, {st})"
        )

    # 4. Explicit True value
    if chk.answer_boolean is True:
        val_note = f" ({chk.key}: {chk.value})" if chk.value not in (True, False, None) else ""
        if lang == "hi":
            if is_negative_q:
                return (
                    f"{prod['title']} [{pid}]: नहीं, ऐसा नहीं है — कैटलॉग के अनुसार इसमें {attr_label} उपलब्ध है{val_note}। "
                    f"(कीमत {_rupee(pr)}, {st})"
                )
            return (
                f"{prod['title']} [{pid}]: जी हाँ, कैटलॉग के अनुसार इसमें {attr_label} उपलब्ध है{val_note}। "
                f"(कीमत {_rupee(pr)}, {st})"
            )
        if is_negative_q:
            return (
                f"{prod['title']} [{pid}]: Nahi, aisa nahi hai — catalogue me verified hai ki isme {attr_label} available hai{val_note}. "
                f"(Price {_rupee(pr)}, {st})"
            )
        return (
            f"{prod['title']} [{pid}]: Haan, catalogue me verified hai ki isme {attr_label} hai{val_note}. "
            f"(Price {_rupee(pr)}, {st})"
        )

    # 5. Concrete non-boolean value (e.g. battery 20 hours, material cotton, 5000 mAh, rating)
    if lang == "hi":
        return f"{prod['title']} [{pid}]: {attr_label} — {chk.value} (कैटलॉग से सत्यापित)। (कीमत {_rupee(pr)}, {st})"
    return f"{prod['title']} [{pid}]: {attr_label} — {chk.value} (catalogue se verified). (Price {_rupee(pr)}, {st})"


def localize_response(
    lang: str,
    decision: ActionDecision,
    parsed: ParsedQuery,
    raw_query: str,
    policy_service: PolicyService,
    total_catalogue: int,
) -> str:
    """Render verified `decision` in the customer's language ('en', 'hi', 'hinglish')."""
    if lang == "en":
        return decision.answer_text

    # 1. Pure Policy Question
    if decision.question_kind == "policy":
        if decision.action == "refuse":
            gap = policy_service.is_policy_gap(raw_query)
            if lang == "hi":
                if gap:
                    return (
                        f"यह जानकारी ({gap}) आधिकारिक स्टोर पॉलिसी में उपलब्ध नहीं है, इसलिए मैं बिना प्रमाण के इसकी पुष्टि नहीं कर सकता। "
                        f"सहायता के लिए Saffron कस्टमर सपोर्ट (Section 8.1) से संपर्क करें।"
                    )
                return (
                    "यह जानकारी आधिकारिक स्टोर पॉलिसी में उपलब्ध नहीं है, इसलिए मैं बिना प्रमाण के उत्तर नहीं दे सकता। "
                    "सहायता के लिए Saffron कस्टमर सपोर्ट (Section 8.1) से संपर्क करें।"
                )
            if gap:
                return (
                    f"Yeh jaankari ({gap}) official store policy me specified nahi hai, isliye main bina verification ke confirm nahi kar sakta. "
                    f"Help ke liye Saffron customer support (Section 8.1) se contact karein."
                )
            return (
                "Yeh jaankari official store policy me available nahi hai, isliye main guess nahi kar sakta. "
                "Help ke liye Saffron customer support (Section 8.1) se contact karein."
            )

        secs_body = _localize_policy_sections(decision.cited_policy_sections, lang, policy_service)
        if lang == "hi":
            return f"आधिकारिक स्टोर पॉलिसी के अनुसार:\n{secs_body}"
        return f"Official store policy ke mutabik:\n{secs_body}"

    # 2. Out-of-catalogue verified refusal
    if parsed.intent == "out_of_catalogue":
        terms = ", ".join(parsed.absent_search_terms) if parsed.absent_search_terms else "यह प्रोडक्ट"
        rel = ", ".join(parsed.related_subcategories) if parsed.related_subcategories else ""
        if lang == "hi":
            base = f"मैंने कैटलॉग के सभी {total_catalogue:,} प्रोडक्ट्स चेक किए — {terms} का कोई सत्यापित (verified) प्रोडक्ट इस कैटलॉग में उपलब्ध नहीं है।"
            if rel:
                base += f" हालाँकि, हमारे पास संबंधित कैटेगरी के प्रोडक्ट्स उपलब्ध हैं: {rel}।"
            return base
        base = f"Maine catalogue ke sabhi {total_catalogue:,} products check kiye — {terms} ka koi verified product is catalogue me available nahi hai."
        if rel:
            base += f" Lekin hamare paas related accessories available hain: {rel}."
        return base

    # 3. Mixed Product + Policy
    if decision.question_kind == "mixed" and decision.matched_products:
        prod = decision.matched_products[0]
        pid = prod["product_id"]
        pr = int(prod["price_inr"])
        st = _stock_label(prod["stock_status"], lang)
        secs_body = _localize_policy_sections(decision.cited_policy_sections, lang, policy_service)
        if lang == "hi":
            head = (
                f"{prod['title']} [{pid}] — कीमत {_rupee(pr)}, {st}।"
                if len(decision.matched_products) == 1
                else f"मेल खाने वाले {len(decision.matched_products)} प्रोडक्ट वेरिएंट मिले (जैसे {prod['title']} [{pid}], {_rupee(pr)})।"
            )
            return f"{head}\n\nलागू आधिकारिक पॉलिसी:\n{secs_body}"
        head = (
            f"{prod['title']} [{pid}] — Price {_rupee(pr)}, {st}."
            if len(decision.matched_products) == 1
            else f"{len(decision.matched_products)} matching product variants mile (jaise {prod['title']} [{pid}], {_rupee(pr)})."
        )
        return f"{head}\n\nApplicable official policy:\n{secs_body}"

    # 4. Clarification response
    if decision.action == "clarify" and decision.matched_products:
        parts = [
            f"{p['title']} [{p['product_id']}] ({_rupee(p['price_inr'])}, {_stock_label(p['stock_status'], lang)})"
            for p in decision.matched_products[:8]
        ]
        if lang == "hi":
            return (
                f"कैटलॉग में {len(decision.matched_products)} मिलते-जुलते प्रोडक्ट्स मिले हैं: "
                + "; ".join(parts)
                + "। कृपया बताएं आप इनमें से कौन सा प्रोडक्ट चाहते हैं?"
            )
        return (
            f"Catalogue me {len(decision.matched_products)} matching products mile hain: "
            + "; ".join(parts)
            + ". Aap inme se kaunsa product chahte hain?"
        )

    # 5. Compare response
    if parsed.intent == "compare" and decision.action == "answer" and len(decision.matched_products) >= 2:
        prods = decision.matched_products
        min_p = min(int(p["price_inr"]) for p in prods)
        cheapest = [p for p in prods if int(p["price_inr"]) == min_p]
        cheapest_str = ", ".join(f"{p['title']} [{p['product_id']}]" for p in cheapest)
        desc = "; ".join(
            f"{p['title']} [{p['product_id']}] — {_rupee(p['price_inr'])} ({_stock_label(p['stock_status'], lang)})"
            for p in prods
        )
        if lang == "hi":
            return f"{desc}। इनमें सबसे कम कीमत वाला विकल्प {cheapest_str} है ({_rupee(min_p)})।"
        return f"{desc}. Inme sabse sasta option {cheapest_str} hai ({_rupee(min_p)})."

    # 6. Superlative (cheapest / costliest / longest battery / highest rated)
    if (parsed.intent == "superlative" or parsed.sort_by in ("price_asc", "price_desc")) and decision.action == "answer" and decision.matched_products:
        chosen = decision.matched_products[0]
        pid = chosen["product_id"]
        pr = int(chosen["price_inr"])
        st = _stock_label(chosen["stock_status"], lang)
        if parsed.sort_by == "battery_desc":
            ok_h, h_val = AttributeEngine.get_field(chosen, "battery_life_hours")
            ok_m, m_val = AttributeEngine.get_field(chosen, "runtime_min")
            bat_str = f"{h_val} hours" if ok_h else f"{m_val} minutes"
            if lang == "hi":
                return f"इनमें सबसे लंबी सत्यापित बैटरी लाइफ {chosen['title']} [{pid}] में है — {bat_str} (कीमत {_rupee(pr)}, {st})।"
            return f"Inme sabse lambi verified battery life {chosen['title']} [{pid}] ki hai — {bat_str} (Price {_rupee(pr)}, {st})."
        if parsed.sort_by == "rating_desc":
            r_val = chosen.get("rating")
            rc = chosen.get("review_count", 0)
            if lang == "hi":
                return f"सबसे अच्छी सत्यापित रेटिंग {chosen['title']} [{pid}] की है — {float(r_val):.1f}/5 ({rc} reviews, कीमत {_rupee(pr)})।"
            return f"Highest verified rating {chosen['title']} [{pid}] ki hai — {float(r_val):.1f}/5 ({rc} reviews, Price {_rupee(pr)})."
        if parsed.sort_by == "price_desc":
            if lang == "hi":
                return f"इनमें सबसे महंगा प्रोडक्ट {chosen['title']} [{pid}] है — कीमत {_rupee(pr)} ({st})।"
            return f"Inme sabse mehenga product {chosen['title']} [{pid}] hai — Price {_rupee(pr)} ({st})."
        if lang == "hi":
            return f"इनमें सबसे सस्ता प्रोडक्ट {chosen['title']} [{pid}] है — कीमत {_rupee(pr)} ({st})।"
        return f"Inme sabse sasta product {chosen['title']} [{pid}] hai — Price {_rupee(pr)} ({st})."

    # 7. Attribute Verification (single product or unverified / missing / false)
    if parsed.intent == "attribute":
        if parsed.unanswerable_topic:
            label = parsed.unanswerable_topic.replace("_", " ")
            if decision.matched_products:
                prod = decision.matched_products[0]
                if lang == "hi":
                    return f"कैटलॉग में {prod['title']} [{prod['product_id']}] के लिए {label} की जानकारी उपलब्ध नहीं है, इसलिए मैं इसकी पुष्टि नहीं कर सकता।"
                return f"Catalogue me {prod['title']} [{prod['product_id']}] ke liye {label} ki jaankari specified nahi hai, isliye main confirm nahi kar sakta."
            if lang == "hi":
                return f"कैटलॉग में प्रोडक्ट्स के लिए {label} की जानकारी संग्रहीत नहीं है।"
            return f"Catalogue me products ke liye {label} ki details available nahi hain."

        if parsed.requested_attribute and decision.matched_products:
            keys, mode = parsed.requested_attribute
            if mode == "discount":
                prod = decision.matched_products[0]
                pr, mrp, disc = int(prod["price_inr"]), int(prod["mrp_inr"]), int(prod["discount_inr"])
                if lang == "hi":
                    return f"{prod['title']} [{prod['product_id']}] पर {_rupee(disc)} की छूट (discount) है (MRP {_rupee(mrp)}, बिक्री मूल्य {_rupee(pr)})।"
                return f"{prod['title']} [{prod['product_id']}] par {_rupee(disc)} ka discount hai (MRP {_rupee(mrp)}, selling price {_rupee(pr)})."

            if len(decision.matched_products) == 1:
                prod = decision.matched_products[0]
                multi_reqs = AttributeEngine.detect_requested_attributes(raw_query)
                if len(multi_reqs) <= 1:
                    return _localize_attribute_explanation(
                        prod, keys, mode, raw_query, lang, parsed.is_negative_question
                    )

        # General evidence investigation result on 1 product
        if decision.matched_products:
            prod = decision.matched_products[0]
            pid = prod["product_id"]
            if decision.action == "answer" and decision.evidence_findings:
                pr = int(prod["price_inr"])
                st = _stock_label(prod["stock_status"], lang)
                if lang == "hi":
                    return f"{prod['title']} [{pid}]: {decision.evidence_findings['summary']} (कीमत {_rupee(pr)}, {st})।"
                return f"{prod['title']} [{pid}]: {decision.evidence_findings['summary']} (Price {_rupee(pr)}, {st})."
            if decision.action == "refuse":
                if lang == "hi":
                    return (
                        f"{prod['title']} [{pid}]: मांगी गई जानकारी इस प्रोडक्ट के कैटलॉग विवरण या विशेषताओं में उपलब्ध नहीं है, "
                        f"इसलिए मैं इसकी पुष्टि नहीं कर सकता (अनुपलब्ध जानकारी को 'नहीं' नहीं माना जाता)।"
                    )
                return (
                    f"{prod['title']} [{pid}]: Yeh specification product ke catalogue attributes ya description me verified nahi hai, "
                    f"isliye main confirm nahi kar sakta (missing info ko false nahi maana jata)."
                )

    # 8. Filter Browse listing
    if decision.action == "answer" and (parsed.intent == "filter_browse" or (len(decision.matched_products) > 1 and parsed.brand)):
        top = decision.matched_products[:5]
        opts_text = "; ".join(
            f"{p['title']} [{p['product_id']}] ({_rupee(p['price_inr'])}, {_stock_label(p['stock_status'], lang)})"
            for p in top
        )
        if lang == "hi":
            return f"कैटलॉग में आपकी शर्तों से मेल खाने वाले {len(decision.matched_products)} सत्यापित (verified) प्रोडक्ट्स मिले हैं: {opts_text}।"
        return f"Catalogue me aapki requirements se match hone wale verified products mile hain: {opts_text}."

    # 9. Single or shared-variant Lookup (price & stock & specs)
    if decision.action == "answer" and decision.matched_products:
        prod = decision.matched_products[0]
        pid = prod["product_id"]
        pr = int(prod["price_inr"])
        mrp = int(prod["mrp_inr"])
        st = _stock_label(prod["stock_status"], lang)
        if len(decision.matched_products) >= 2:
            if lang == "hi":
                return f"सभी {len(decision.matched_products)} मेल खाने वाले वेरिएंट्स (जैसे {prod['title']} [{pid}]) की कीमत {_rupee(pr)} है और अभी {st} हैं।"
            return f"Sabhi {len(decision.matched_products)} matching variants (jaise {prod['title']} [{pid}]) ki price {_rupee(pr)} hai aur abhi {st} hain."

        mrp_note_hi = f" (MRP {_rupee(mrp)}, बचत {_rupee(mrp - pr)})" if mrp > pr else ""
        mrp_note_hl = f" (MRP {_rupee(mrp)}, save {_rupee(mrp - pr)})" if mrp > pr else ""

        if "Verified specs — " in decision.answer_text:
            specs_part = decision.answer_text.split("Verified specs — ", 1)[1]
            if lang == "hi":
                return f"{prod['title']} [{pid}] की कीमत {_rupee(pr)}{mrp_note_hi} है और यह अभी {st} है। सत्यापित स्पेसिफिकेशन्स — {specs_part}"
            return f"{prod['title']} [{pid}] ki price {_rupee(pr)}{mrp_note_hl} hai aur yeh abhi {st} hai. Verified specs — {specs_part}"

        if lang == "hi":
            return f"{prod['title']} [{pid}] की कीमत {_rupee(pr)}{mrp_note_hi} है और यह अभी {st} है।"
        return f"{prod['title']} [{pid}] ki price {_rupee(pr)}{mrp_note_hl} hai aur yeh abhi {st} hai."

    # 10. Generic Refusal fallback
    if decision.action == "refuse":
        if lang == "hi":
            return "क्षमा करें, यह प्रोडक्ट हमारे कैटलॉग में उपलब्ध नहीं है।"
        return "Sorry, yeh product hamare catalogue me available nahi hai."

    return decision.answer_text
