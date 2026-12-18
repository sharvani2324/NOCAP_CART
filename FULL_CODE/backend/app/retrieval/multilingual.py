"""Multilingual (English / Hindi Devanagari / Hinglish) Language Detection & Query Normalizer."""
from __future__ import annotations

import re
import unicodedata
from typing import Dict, Literal

LanguageCode = Literal["en", "hi", "hinglish"]

DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

# Unambiguous Roman-Hindi / Hinglish tokens (excludes ambiguous English words like "is", "me", "in")
HINGLISH_LEXICON = {
    "mujhe", "mujhko", "hume", "humein", "humko", "mera", "meri", "mere",
    "aapka", "aapke", "aapki", "tumhara", "kya", "kyu", "kyun", "kyon",
    "kaise", "kaisa", "kaisi", "kab", "kahan", "kidhar", "kitne", "kitna",
    "kitni", "kaun", "kaunsa", "kaunsi", "kaunse", "konsa", "konsi", "konse",
    "wala", "wali", "wale", "dikhao", "dikha", "dikhaen", "dikhaiye", "dikhana",
    "batao", "bataiye", "bataye", "batana", "chahiye", "chaahiye", "chahie",
    "milega", "milegi", "milenge", "milta", "milti", "milte", "hai", "hain",
    "hoga", "hogi", "honge", "karo", "karen", "karna", "sakta", "sakti",
    "sakte", "nahi", "nahin", "nai", "ke", "ki", "ka", "ko", "mein", "se",
    "pe", "liye", "aur", "bhi", "toh", "yeh", "woh", "iska", "iski", "iske",
    "isme", "inme", "inmein", "unka", "unki", "unke", "unme", "sabse",
    "sasta", "sasti", "saste", "mehenga", "mehengi", "mehnga", "accha",
    "achha", "acche", "achhe", "acchi", "achhi", "badiya", "badhiya",
    "andar", "upar", "neeche", "niche", "zyada", "jyada", "rupaye", "rupye",
    "rupiya", "wapas", "waapas", "kharab", "tuta", "toota", "tooti", "paise",
    "dono", "rakhte", "bechte", "pehla", "pehli", "dusra", "dusri", "teesra",
    "aakhri", "dhul", "chalega", "aayega", "lagega", "lagta", "bhig", "paani",
    "saal", "bacche", "bacchon", "chota", "bada", "galat", "moti", "wajan",
}

HINGLISH_PHRASE_RE = re.compile(
    r"\b(?:ke\s+(?:under|andar|neeche|liye|paas)|se\s+(?:kam|zyada|upar)|is\s+(?:me|product|phone|laptop|bag|item)|"
    r"ye\s+(?:product|phone|laptop|bag|dono)|tell\s+me\s+.*\bhai\b|kya\s+hai|hai\s+kya)\b",
    re.I,
)


def detect_language(text: str) -> LanguageCode:
    """Automatically detect whether input is Hindi ('hi'), Hinglish ('hinglish'), or English ('en')."""
    s = unicodedata.normalize("NFKC", text or "").strip()
    if not s:
        return "en"

    # Strip SKU tokens and numeric expressions before counting script tokens
    cleaned = re.sub(r"\bSKU-[A-Z0-9]+\b", " ", s, flags=re.I)
    deva_words = re.findall(r"[\u0900-\u097F]+", cleaned)
    latin_words = re.findall(r"[A-Za-z]+", cleaned)

    if deva_words:
        # Pure Hindi or predominantly Devanagari sentences -> 'hi'
        # Mixed Devanagari + substantial English tokens (latin > deva and >= 3 latin words) -> 'hinglish'
        if len(latin_words) > len(deva_words) + 1 and len(latin_words) >= 3:
            return "hinglish"
        return "hi"

    low_words = [w.lower() for w in latin_words]
    if any(w in HINGLISH_LEXICON for w in low_words) or HINGLISH_PHRASE_RE.search(cleaned):
        return "hinglish"

    return "en"


# Phrase-level Hindi (Devanagari) -> English/Hinglish shopping equivalents
HINDI_PHRASES: Dict[str, str] = {
    "पैसे वापस": "refund",
    "कैश ऑन डिलीवरी": "cod",
    "फ्री डिलीवरी": "free delivery",
    "मुफ्त डिलीवरी": "free delivery",
    "ऑर्डर कैंसल": "order cancel",
    "ऑर्डर रद्द": "order cancel",
    "सबसे सस्ता": "cheapest",
    "सबसे सस्ती": "cheapest",
    "सबसे सस्ते": "cheapest",
    "सबसे कम कीमत": "lowest price",
    "सबसे महंगा": "most expensive",
    "सबसे महंगी": "most expensive",
    "लॉन्ग बैटरी": "long battery",
    "बैटरी बैकअप": "battery life",
    "वाटर रेजिस्टेंट": "water resistant",
    "वॉटर रेजिस्टेंट": "water resistant",
    "वाटरप्रूफ": "waterproof",
    "वॉटरप्रूफ": "waterproof",
    "नहीं है क्या": "nahi hai kya",
    "कौन सा": "kaunsa",
    "कौन सी": "kaunsi",
    "कौन से": "kaunse",
    "इस में": "isme",
    "इन में": "inme",
    "उन में": "inme",
    "स्टॉक में": "in stock",
    "आउट ऑफ स्टॉक": "out of stock",
    "ऑउट ऑफ स्टॉक": "out of stock",
    "ब्रांड वारंटी": "brand warranty",
    "स्पोर्ट्स शूज़": "sports shoes",
    "स्पोर्ट्स शूज": "sports shoes",
    "रनिंग शूज़": "running shoes",
    "रनिंग शूज": "running shoes",
    "वॉकिंग शूज़": "walking shoes",
    "वॉकिंग शूज": "walking shoes",
    "सॉफ्ट टॉय": "soft toy",
    "टेडी बियर": "teddy bear",
    "वॉटर बॉटल": "water bottle",
    "पानी की बोतल": "water bottle",
    "लंच बॉक्स": "lunch box",
    "प्रेशर कुकर": "pressure cooker",
    "एयर फ्रायर": "air fryer",
    "मिक्सर ग्राइंडर": "mixer grinder",
    "हेयर ड्रायर": "hair dryer",
    "फेस वॉश": "face wash",
    "बॉडी लोशन": "body lotion",
    "हेयर ऑयल": "hair oil",
    "लिप बाम": "lip balm",
    "पावर बैंक": "power bank",
    "पॉवर बैंक": "power bank",
    "मोबाइल स्टैंड": "mobile stand",
    "लैपटॉप बैग": "laptop bag",
    "लैपटॉप स्लीव": "laptop sleeve",
    "ब्लूटूथ स्पीकर": "bluetooth speaker",
    "डेटा केबल": "usb cable",
    "यूएसबी केबल": "usb cable",
    "योगा मैट": "yoga mat",
    "क्रिकेट बैट": "cricket bat",
    "डाइनिंग सेट": "dinner set",
    "डिनर सेट": "dinner set",
    "कितने दिन में": "kitne din me",
    "कितने दिनों में": "kitne din me",
    "कितने दिन": "kitne din",
    "कस्टमर सपोर्ट": "customer support",
    "खोल दी": "opened",
    "खोल दिया": "opened",
}

HINDI_WORDS: Dict[str, str] = {
    # Pronouns / fillers / request verbs
    "मुझे": "mujhe",
    "मुझको": "mujhe",
    "हमें": "mujhe",
    "मेरे": "my",
    "मेरा": "my",
    "मेरी": "my",
    "हमारा": "our",
    "यह": "ye",
    "ये": "ye",
    "इस": "is",
    "वह": "wo",
    "वो": "wo",
    "इसमें": "isme",
    "इनमें": "inme",
    "उनमें": "inme",
    "इसका": "iska",
    "इसकी": "iski",
    "इसके": "iske",
    "उसका": "iska",
    "उसकी": "iski",
    "उसके": "iske",
    "दोनों": "both",
    "दो": "two",
    "सभी": "all",
    "सब": "all",
    "पहला": "first one",
    "पहली": "first one",
    "दूसरा": "second one",
    "दूसरी": "second one",
    "तीसरा": "third one",
    "आखिरी": "last one",
    "के": "ke",
    "की": "ki",
    "का": "ka",
    "को": "ko",
    "में": "me",
    "से": "se",
    "पर": "on",
    "पे": "pe",
    "लिए": "for",
    "है": "hai",
    "हैं": "hai",
    "हो": "ho",
    "क्या": "kya",
    "कैसे": "kaise",
    "कब": "kab",
    "कहाँ": "where",
    "कहां": "where",
    "कितने": "kitne",
    "कितना": "kitna",
    "कितनी": "kitni",
    "कौन": "which",
    "कौनसा": "kaunsa",
    "कौनसी": "kaunsi",
    "कौनसे": "kaunse",
    "सा": "",
    "सी": "",
    "वाला": "wala",
    "वाली": "wali",
    "वाले": "wale",
    "दिखाओ": "show",
    "दिखाएं": "show",
    "दिखाइए": "show",
    "दिखा": "show",
    "खोजो": "find",
    "ढूंढो": "find",
    "बताओ": "tell",
    "बताइए": "tell",
    "बता": "tell",
    "चाहिए": "chahiye",
    "मिलेगा": "milega",
    "मिलेगी": "milegi",
    "मिलती": "milti",
    "मिलता": "milta",
    "मिलते": "milte",
    "खरीदना": "buy",
    "सकता": "can",
    "सकते": "can",
    "सकती": "can",
    "कर": "kar",
    "करो": "karo",
    "करें": "karo",
    "और": "and",
    "या": "or",
    "भी": "also",
    "तो": "then",
    "जो": "that",
    "नहीं": "nahi",
    "ना": "no",
    "हाँ": "yes",
    "हां": "yes",
    "अच्छा": "good",
    "अच्छे": "good",
    "अच्छी": "good",
    "बढ़िया": "good",
    "बेस्ट": "best",
    "बेहतरीन": "best",
    "कम्फर्टेबल": "comfortable",
    "आरामदायक": "comfortable",
    # Price / budget
    "रुपये": "rupees",
    "रुपए": "rupees",
    "रुपया": "rupees",
    "कीमत": "price",
    "प्राइस": "price",
    "दाम": "price",
    "भाव": "price",
    "रेट": "rate",
    "नीचे": "under",
    "अंदर": "under",
    "कम": "under",
    "तक": "upto",
    "बजट": "budget",
    "सस्ता": "cheap",
    "सस्ती": "cheap",
    "सस्ते": "cheap",
    "महंगा": "expensive",
    "महंगी": "expensive",
    "छूट": "discount",
    "डिस्काउंट": "discount",
    # Policy terms
    "पॉलिसी": "policy",
    "रिटर्न": "return",
    "वापस": "return",
    "वापसी": "return",
    "रिफंड": "refund",
    "एक्सचेंज": "exchange",
    "बदल": "exchange",
    "डिलीवरी": "delivery",
    "शिपिंग": "shipping",
    "मुफ्त": "free",
    "फ्री": "free",
    "चार्ज": "charge",
    "शुल्क": "fee",
    "कैंसल": "cancel",
    "रद्द": "cancel",
    "वारंटी": "warranty",
    "गारंटी": "warranty",
    "खराब": "damaged",
    "टूटा": "damaged",
    "टूटी": "damaged",
    "भुगतान": "payment",
    "पेमेंट": "payment",
    "पैसा": "money",
    "पैसे": "money",
    "सीओडी": "cod",
    "कूपन": "coupon",
    "ऑफर": "offer",
    "सपोर्ट": "support",
    "संपर्क": "contact",
    "दिन": "days",
    "दिनों": "days",
    "महीने": "months",
    "महीना": "month",
    "साल": "years",
    "हफ्ते": "weeks",
    "हफ़्ते": "weeks",
    # Categories, products & attributes
    "प्रोडक्ट": "product",
    "प्रोडक्ट्स": "products",
    "आइटम": "item",
    "सामान": "product",
    "ब्रांड": "brand",
    "कंपनी": "brand",
    "कलर": "colour",
    "रंग": "colour",
    "साइज": "size",
    "साइज़": "size",
    "मटेरियल": "material",
    "मटीरियल": "material",
    "कपड़ा": "material",
    "स्पेसिफिकेशन": "specs",
    "स्पेसिफिकेशन्स": "specs",
    "फीचर्स": "features",
    "विवरण": "description",
    "रेटिंग": "rating",
    "रिव्यू": "review",
    "स्टोरेज": "storage",
    "रैम": "ram",
    "कैमरा": "camera",
    "डिस्प्ले": "display",
    "प्रोसेसर": "processor",
    "पर्दे": "curtains",
    "पर्दा": "curtains",
    "कंटेनर": "container",
    "कंटेनर्स": "containers",
    "चादर": "bedsheet",
    "बेडशीट": "bedsheet",
    "तौलिया": "towel",
    "कुर्ता": "kurta",
    "कुर्ते": "kurta",
    "कुर्ती": "kurti",
    "साड़ी": "saree",
    "कमीज": "shirt",
    "शर्ट": "shirt",
    "टीशर्ट": "t-shirt",
    "जींस": "jeans",
    "जैकेट": "jacket",
    "हुडी": "hoodie",
    "कपड़े": "clothes",
    "जूते": "shoes",
    "जूता": "shoes",
    "जूतों": "shoes",
    "शूज़": "shoes",
    "शूज": "shoes",
    "स्पोर्ट्स": "sports",
    "रनिंग": "running",
    "चप्पल": "slippers",
    "सैंडल": "sandals",
    "स्नीकर्स": "sneakers",
    "बैग": "bag",
    "बैग्स": "bags",
    "बैकपैक": "backpack",
    "बटुआ": "wallet",
    "वॉलेट": "wallet",
    "ट्रॉली": "trolley",
    "केतली": "kettle",
    "कुकर": "cooker",
    "तवा": "tawa",
    "कड़ाही": "kadai",
    "कढ़ाई": "kadai",
    "पैन": "pan",
    "बोतल": "bottle",
    "मिक्सर": "mixer",
    "पंखा": "fan",
    "फैन": "fan",
    "आयरन": "iron",
    "प्रेस": "iron",
    "हीटर": "heater",
    "टोस्टर": "toaster",
    "ब्लेंडर": "blender",
    "चार्जर": "charger",
    "केबल": "cable",
    "माउस": "mouse",
    "कीबोर्ड": "keyboard",
    "स्पीकर": "speaker",
    "ईयरफोन": "earphones",
    "इयरफोन": "earphones",
    "इयरफ़ोन": "earphones",
    "ईयरबड्स": "earbuds",
    "ईयरबड": "earbuds",
    "इयरबड्स": "earbuds",
    "इयरबड": "earbuds",
    "सील": "seal",
    "जीएसटी": "gst",
    "टैक्स": "tax",
    "अलग": "extra",
    "खोल": "open",
    "हेडफोन": "headphones",
    "हेडफ़ोन": "headphones",
    "माइक": "mic",
    "ब्लूटूथ": "bluetooth",
    "वायरलेस": "wireless",
    "बैटरी": "battery",
    "स्मार्टफोन": "smartphone",
    "स्मार्टफ़ोन": "smartphone",
    "फोन": "phone",
    "फ़ोन": "phone",
    "मोबाइल": "mobile",
    "लैपटॉप": "laptop",
    "लैपटॉप्स": "laptops",
    "टीवी": "tv",
    "घड़ी": "watch",
    "ट्रिमर": "trimmer",
    "शैम्पू": "shampoo",
    "सनस्क्रीन": "sunscreen",
    "परफ्यूम": "perfume",
    "फुटबॉल": "football",
    "बल्ला": "cricket bat",
    "रैकेट": "racket",
    "डंबल": "dumbbell",
    "दस्ताने": "gloves",
    "कैलकुलेटर": "calculator",
    "पेन": "pen",
    "कलम": "pen",
    "नोटबुक": "notebook",
    "कॉपी": "notebook",
    "पेंसिल": "pencil",
    "खिलौना": "toy",
    "खिलौने": "toys",
    "पहेली": "puzzle",
    "इंच": "inch",
    "वाट": "watt",
    "लीटर": "litre",
    "ग्राम": "g",
    "किलो": "kg",
    # Materials & colours & gender
    "कॉटन": "cotton",
    "सूती": "cotton",
    "सिल्क": "silk",
    "रेशमी": "silk",
    "लिनन": "linen",
    "स्टील": "steel",
    "कांच": "glass",
    "प्लास्टिक": "plastic",
    "लेदर": "leather",
    "चमड़ा": "leather",
    "काला": "black",
    "काले": "black",
    "काली": "black",
    "सफेद": "white",
    "सफ़ेद": "white",
    "नीला": "blue",
    "नीले": "blue",
    "नीली": "blue",
    "लाल": "red",
    "हरा": "green",
    "हरे": "green",
    "हरी": "green",
    "पीला": "yellow",
    "पीले": "yellow",
    "पीली": "yellow",
    "गुलाबी": "pink",
    "भूरा": "brown",
    "बैंगनी": "purple",
    "नारंगी": "orange",
    "ग्रे": "grey",
    "पुरुष": "men",
    "पुरुषों": "men",
    "महिला": "women",
    "महिलाओं": "women",
    "लड़कों": "boys",
    "लड़कियों": "girls",
    "बच्चों": "kids",
    "बच्चे": "kids",
    "उपलब्ध": "available",
    "स्टॉक": "stock",
    "तुलना": "compare",
}

# Phonetic transliteration fallback for Devanagari brand/product tokens
_DEVA_CONSONANTS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "n",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "f", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh",
    "ष": "sh", "स": "s", "ह": "h", "क़": "q", "ख़": "kh",
    "ग़": "g", "ज़": "z", "ड़": "r", "ढ़": "rh", "फ़": "f",
}
_DEVA_VOWELS = {
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo",
    "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऋ": "ri",
}
_DEVA_MATRAS = {
    "ा": "a", "ि": "i", "ी": "i", "ु": "u", "ू": "u",
    "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "ृ": "ri",
    "ं": "n", "ँ": "n", "ः": "h", "्": "", "़": "",
}


def _transliterate_deva_word(word: str) -> str:
    out = []
    i = 0
    while i < len(word):
        ch = word[i]
        if ch in _DEVA_VOWELS:
            out.append(_DEVA_VOWELS[ch])
        elif ch in _DEVA_CONSONANTS:
            out.append(_DEVA_CONSONANTS[ch])
            nxt = word[i + 1] if i + 1 < len(word) else ""
            if nxt not in _DEVA_MATRAS and nxt != "्" and i + 1 < len(word):
                out.append("a")
        elif ch in _DEVA_MATRAS:
            out.append(_DEVA_MATRAS[ch])
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def normalize_multilingual_query(text: str) -> str:
    """Convert Unicode/Devanagari Hindi + informal variants into normalized English/Hinglish text."""
    s = unicodedata.normalize("NFKC", text or "").translate(DEVANAGARI_DIGITS).strip()
    if not s:
        return ""

    # Replace multi-word Hindi phrases longest-first
    for hi_phrase, en_phrase in sorted(HINDI_PHRASES.items(), key=lambda kv: -len(kv[0])):
        if hi_phrase in s:
            s = s.replace(hi_phrase, f" {en_phrase} ")

    # Tokenize keeping Latin, numbers (including commas like 1,500), punctuation, and Devanagari letter/digit runs (exclude danda । ॥)
    tokens = re.findall(r"[\u0900-\u0963\u0966-\u097F]+|[A-Za-z0-9.,₹/-]+|[^\s]", s)
    mapped = []
    for tok in tokens:
        if re.search(r"[\u0900-\u0963\u0966-\u097F]", tok):
            if tok in HINDI_WORDS:
                val = HINDI_WORDS[tok]
                if val:
                    mapped.append(val)
            else:
                mapped.append(_transliterate_deva_word(tok))
        else:
            mapped.append(tok)

    result = re.sub(r"\s+", " ", " ".join(mapped)).strip()
    # Normalize common English/Hinglish spelling typos without over-rewriting brand names
    typo_fixes = {
        r"\bcurt(?:ain|an|in|ian)s?\b": "curtains",
        r"\bsmart\s*phones?\b": "smartphone",
        r"\bhead\s*phones?\b": "headphones",
        r"\bhead\s*sets?\b": "headphones",
        r"\bear\s*buds?\b": "earbuds",
        r"\bear\s*phones?\b": "earphones",
        r"\bblue\s*tooth\b": "bluetooth",
        r"\bblu\s*tooth\b": "bluetooth",
        r"\btrimer\b": "trimmer",
        r"\bwarr?ant[ye]\b": "warranty",
        r"\bguarent[ey]+\b": "warranty",
        r"\bdeliv[ea]ry\b": "delivery",
        r"\bcancle\b": "cancel",
        r"\brefaund\b": "refund",
        r"\bret[ue]rn\b": "return",
        r"\bcott?on\b": "cotton",
        r"\bshoo?z\b": "shoes",
        r"\bbat[ea]r[yi]\b": "battery",
        r"\bwater\s*prof\b": "waterproof",
        r"\bcolou?r\b": "colour",
        r"\bmobil\b": "mobile",
        r"\bfone\b": "phone",
        r"\bleptop\b": "laptop",
    }
    for rx, rep in typo_fixes.items():
        result = re.sub(rx, rep, result, flags=re.IGNORECASE)
    return result
