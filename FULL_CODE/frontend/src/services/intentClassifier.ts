import type { AppView } from '../types'

export type IntentCategory =
  | 'PRODUCT_SEARCH'
  | 'PRODUCT_INFORMATION'
  | 'PRODUCT_COMPARISON'
  | 'SECTION_NAVIGATION'
  | 'POLICY_QUESTION'
  | 'GENERAL_QUESTION'

export interface IntentContext {
  view: AppView
  hasInspectedProduct?: boolean
  compareCount?: number
  hasPendingConfirm?: boolean
}

export type ComparisonPlan =
  | {
      kind: 'dual_terms'
      leftTerm: string
      rightTerm: string
      leftOrdinal: number | null
      rightOrdinal: number | null
    }
  | {
      kind: 'pool_select'
      searchPrompt: string
      cleanQuery: string
      requestedCount: number
      useContextFirst: boolean
      sortByCheapest: boolean
    }
  | { kind: 'contextual_top_two' }
  | { kind: 'followup_question'; question: string }
  | { kind: 'add_current' }
  | { kind: 'add_ordinal'; index: number }
  | { kind: 'remove_ordinal'; index: number }
  | { kind: 'clear' }
  | { kind: 'ambiguous_single'; query: string }

export interface ClassifiedIntent {
  category: IntentCategory
  raw: string
  normalized: string
  targetView?: AppView
  goBack?: boolean
  searchThisProduct?: boolean
  showMoreProducts?: boolean
  navigationClarify?: boolean
  navigationClarifyReason?: string
  searchQuery?: string
  searchMinPrice?: string
  searchMaxPrice?: string
  searchCategory?: string
  searchSubCategory?: string
  searchBrand?: string
  searchMaterial?: string
  searchColour?: string
  searchSize?: string
  comparisonPlan?: ComparisonPlan
}

const ORDINAL_TOKENS: Record<string, number> = {
  '1': 0,
  '1st': 0,
  first: 0,
  one: 0,
  pehla: 0,
  pehli: 0,
  '2': 1,
  '2nd': 1,
  second: 1,
  two: 1,
  dusra: 1,
  doosra: 1,
  dusri: 1,
  '3': 2,
  '3rd': 2,
  third: 2,
  three: 2,
  teesra: 2,
  tisra: 2,
  teesri: 2,
  '4': 3,
  '4th': 3,
  fourth: 3,
  four: 3,
  last: -1,
}

export function extractOrdinalRef(phrase: string): number | null {
  const norm = phrase.trim().toLowerCase()
  if (/^(?:this|this\s+one|current|selected)$/i.test(norm)) return 0
  const m = norm.match(
    /^(?:the\s+)?(first|1st|second|2nd|third|3rd|fourth|4th|last|pehla|dusra|teesra)(?:\s+(?:one|product|item|option|result))?$/i,
  )
  if (m) {
    const key = m[1].toLowerCase()
    if (key in ORDINAL_TOKENS) return ORDINAL_TOKENS[key]
  }
  const numM = norm.match(/^(?:product|item|option|number|#)\s*(\d+)$/i)
  if (numM) {
    const val = Number.parseInt(numM[1], 10)
    if (val >= 1 && val <= 20) return val - 1
  }
  return null
}

const SECTION_KEYWORDS: Array<{ view: AppView; patterns: RegExp[] }> = [
  {
    view: 'discover',
    patterns: [
      /\bproduct\s+discovery(\s+section|\s+page)?\b/,
      /\bproduct\s+directory(\s+section|\s+page)?\b/,
      /\bdirectory(\s+section|\s+page)?\b/,
      /\bdiscover(\s+section|\s+page|\s+catalogue|\s+catalog|\s+products?)\b/,
      /\bdiscovery(\s+section|\s+page)?\b/,
      /\b(the\s+)?product\s+catalog(?:ue)?(\s+section|\s+page)?\b/,
      /\b(the\s+)?catalog(?:ue)?(\s+section|\s+page)?\b/,
      /\b(?:available|all)\s+products\b/,
      /\bstart\s+shopping\b/,
      /\bshopping\s+page\b/,
      /\bmujhe\s+products?\s+dekhn[ae]\s+hai[n]?\b/,
      /\bproducts?\s+dekhn[ae]\s+hai[n]?\b/,
      /(?:डिस्कवरी|डायरेक्टरी|कैटलॉग|प्रोडक्ट्स?\s+देख)/,
    ],
  },
  {
    view: 'compare',
    patterns: [
      /\bcompare\s+(?:the\s+)?products?(\s+section|\s+page)?\b/,
      /\bproduct\s+comparison(\s+section|\s+page)?\b/,
      /\b(the\s+)?comparison(\s+section|\s+page|\s+view)?\b/,
      /\bcompare(\s+section|\s+page)?$/,
      /\bi\s+want\s+to\s+compare(\s+two)?(\s+the)?\s+products?\b/,
      /\bmujhe\s+products?\s+compare\s+karn[ae]\s+hai[n]?\b/,
      /\bproducts?\s+compare\s+karn[ae]\s+hai[n]?\b/,
      /(?:कंपेयर|तुलना)/,
    ],
  },
  {
    view: 'chat',
    patterns: [
      /\b(my\s+)?shopping\s+assistant\b/,
      /\b(the\s+)?ai\s+(shopping\s+)?assistant\b/,
      /\b(the\s+)?assistant(\s+section|\s+page)?\b/,
      /\b(the\s+)?chatbot\b/,
      /\bchat(\s+section|\s+page|\s+workspace)?\b/,
      /\b(?:i\s+want\s+to\s+ask|ask)\s+(?:a\s+)?(?:shopping\s+)?question\b/,
      /(?:असिस्टेंट|चैट)/,
    ],
  },
  {
    view: 'landing',
    patterns: [
      /\bhome\s*page\b/,
      /\b(the\s+)?home(\s+section)?\b/,
      /\blanding(\s+page|\s+section)?\b/,
      /\bmain\s+page\b/,
      /\bstart\s+page\b/,
      /(?:होम\s*पेज|होम)/,
    ],
  },
]

const NAV_VERB_REGEX =
  /\b(take\s+me(\s+back)?\s+(?:to|home)|navigate(\s+me)?\s+to|go(\s+back)?\s+(?:to|home)|switch\s+to|open|visit|bring\s+me\s+to|move\s+to|head\s+to|jump\s+to|back\s+(?:to|home)|return\s+(?:to|home)|show(\s+me)?|i\s+want\s+to|kholo|jao|dikhao|le\s+chalo|dekhn[ae]|karn[ae])\b/i

const BARE_SECTION_REGEX =
  /^(product\s+discovery|product\s+directory|directory|discovery|discover\s+products?|product\s+catalog(?:ue)?|catalog(?:ue)?|compare(\s+(?:the\s+)?products?)?|product\s+comparison|comparison(\s+section)?|ai\s+assistant|shopping\s+assistant|assistant|home|homepage|home\s+page|landing\s+page|start\s+shopping)$/i

const POLICY_REGEX =
  /\b(return(?:able)?(\s+policy|\s+window|\s+eligible|\s+eligibility)?|refund|replace(?:ment)?|exchange|policy|policies|shipping(\s+charge|\s+charges|\s+fee)?|free\s+delivery|delivery\s+charge|cancell?(?:ation)?|non[- ]returnable|payment\s+method|cod|cash\s+on\s+delivery|upi|customer\s+support|warranty(\s+policy)?|how\s+many\s+days\s+(?:do\s+i\s+have\s+to\s+|for\s+)?return)\b/i

/**
 * Product information / description / specs questions MUST be answered inside AI Assistant chat,
 * NEVER triggering Product Discovery navigation.
 */
const PRODUCT_INFO_REGEX =
  /\b(tell\s+me\s+(?:more\s+)?about|about\s+(?:this|it|the)|description\s+of|describe|specifications?\s+of|specs\s+of|features?\s+of|details?\s+of|used\s+for|what\s+is\s+(?:this|the)\b.*\bused\s+for|what\s+are\s+the\s+(?:features|specs|specifications|details)|give\s+me\s+(?:the\s+)?(?:description|specs|specifications|features|details)|show\s+me\s+(?:the\s+)?(?:description|specs|specifications|features|details)|how\s+much\s+(?:does|is)\s+this|price\s+of\s+(?:this|it)|warranty\s+(?:of|on|for)|what\s+about\s+(?:its|the)\s+warranty|material\s+of|battery\s+(?:life|capacity)\s+of|is\s+(?:this|it)\s+(?:in\s+stock|available|water|wireless|rechargeable|cotton|dishwasher))\b/i

const GENERAL_APP_REGEX =
  /^(?:what\s+can\s+i\s+do\s+here|how\s+does\s+this(\s+work|\s+page\s+work|\s+section\s+work)?|where\s+am\s+i|which\s+section\s+is\s+this|what\s+sections?\s+(?:are|do\s+you\s+have)|help|what\s+can\s+you\s+do|guide\s+me)\b/i

const EXPLICIT_SEARCH_REGEX = /^(?:search(?:\s+for|\s+up)?|find(?:\s+me)?|look\s+(?:for|up)|check(?:\s+for)?|show(?:\s+me)?|browse(?:\s+for)?|get(?:\s+me)?)\s+(.+)$/i
const HINGLISH_SEARCH_REGEX = /^(?:mujhe\s+)?(.+?)\s+(?:dikhao|dikhaiye|dhundo|search\s+karo)$/i

function normalizeText(text: string): string {
  return text
    .trim()
    .toLowerCase()
    .replace(/[।.!?]+$/g, '')
    // Separate attached numeric+unit tokens cleanly (e.g. 5mm -> 5 mm, 1.5l -> 1.5 l, 500ml -> 500 ml)
    .replace(/\b(\d+(?:\.\d+)?)(mm|cm|ml|mah|kg|gm|grams?|ltr|litres?|liters?|inch|watts?|pcs|pack|ft|l|w)\b/g, '$1 $2')
    .replace(/\b(\d+(?:\.\d+)?)g\b(?!\s*(?:phone|mobile|network|lte|sim|router))/g, '$1 g')
    // Normalize common minor ASR variations cleanly without altering real product names
    .replace(/\b(?:compere|camper)\b/g, 'compare')
    .replace(/\bcomparision\b/g, 'comparison')
    .replace(/\bcatlog\b/g, 'catalogue')
    .replace(/\basistant\b/g, 'assistant')
    .replace(/\bdiscovry\b/g, 'discovery')
    .replace(/\b(?:खोलो|खोलिए)\b/g, 'kholo')
    .replace(/\b(?:दिखाओ|दिखाइए)\b/g, 'dikhao')
    .replace(/\b(?:जाओ|चलो)\b/g, 'jao')
    .replace(/\b(?:प्रोडक्ट्स|प्रोडक्ट)\b/g, 'products')
    .replace(/\s+/g, ' ')
}

function matchImplementedSection(norm: string): AppView | undefined {
  for (const entry of SECTION_KEYWORDS) {
    if (entry.patterns.some((p) => p.test(norm))) {
      return entry.view
    }
  }
  return undefined
}

const DISCOVERY_COLOURS = [
  'black', 'white', 'grey', 'gray', 'blue', 'pink', 'green', 'red', 'purple',
  'brown', 'navy', 'beige', 'teal', 'orange', 'maroon', 'tan', 'yellow', 'olive',
  'cream', 'silver', 'charcoal', 'lavender', 'peach', 'gold', 'assorted',
]

const DISCOVERY_MATERIALS = [
  'triply stainless steel', 'hard anodised aluminium', 'cotton denim', 'cotton blend',
  'cotton silk', 'silk blend', 'natural rubber', 'stainless steel', 'stretch denim',
  'non-stick aluminium', 'pp plastic', 'abs plastic', 'cast iron', 'synthetic leather',
  'faux leather', 'plush polyester', 'opal glass', 'neoprene coated', 'rubber coated',
  'metal mesh', 'pvc coated', 'carbon fibre', 'cotton', 'linen', 'polyester', 'rayon',
  'fleece', 'glass', 'steel', 'tpe', 'pvc', 'melamine', 'nylon', 'canvas', 'neoprene',
  'aluminium', 'silicone', 'denim', 'leather', 'wood', 'jute', 'silk',
]

function extractDiscoverySearchParams(phrase: string): {
  query: string
  minPrice?: string
  maxPrice?: string
  material?: string
  colour?: string
  size?: string
} {
  let working = phrase.trim()
  let minPrice: string | undefined
  let maxPrice: string | undefined
  let material: string | undefined
  let colour: string | undefined
  let size: string | undefined

  const underMatch = working.match(
    /\b(?:under|below|less\s+than|up\s+to|within|max(?:imum)?)\s*(?:₹|rs\.?|inr)?\s*([\d,]+)(?:\s*(?:rupees?|rupay|rs\.?|inr))?/i,
  )
  if (underMatch) {
    maxPrice = underMatch[1].replace(/,/g, '')
    working = working.replace(underMatch[0], ' ')
  } else {
    const hinglishUnder = working.match(
      /(?:₹|rs\.?|inr)?\s*([\d,]+)\s*(?:rupees?|rupay|rs\.?|inr)?\s*(?:ke\s+(?:andar|neeche|under)|se\s+kam)\b/i,
    )
    if (hinglishUnder) {
      maxPrice = hinglishUnder[1].replace(/,/g, '')
      working = working.replace(hinglishUnder[0], ' ')
    }
  }

  const aboveMatch = working.match(
    /\b(?:above|over|more\s+than|min(?:imum)?|at\s+least)\s*(?:₹|rs\.?|inr)?\s*([\d,]+)(?:\s*(?:rupees?|rupay|rs\.?|inr))?/i,
  )
  if (aboveMatch) {
    minPrice = aboveMatch[1].replace(/,/g, '')
    working = working.replace(aboveMatch[0], ' ')
  }

  // Material extraction ("made of cotton", "products in stainless steel")
  const madeOfMatch = working.match(/\b(?:made\s+(?:out\s+)?of|with\s+material|material(?:\s+of)?)\s+([a-z0-9\-\s]{2,30}?)(?=\s+(?:under|below|above|over|in|for|with|and)\b|$)/i)
  for (const mat of DISCOVERY_MATERIALS) {
    const matRx = new RegExp(`\\b${mat.replace(/[-/\\^$*+?.()|[\]{}]/g, '\\$&')}\\b`, 'i')
    if (madeOfMatch && matRx.test(madeOfMatch[1])) {
      material = mat
      working = working.replace(madeOfMatch[0], ' ')
      break
    }
    if (/\b(?:made\s+of|material)\b/i.test(working) && matRx.test(working)) {
      material = mat
      working = working.replace(matRx, ' ').replace(/\b(?:made\s+(?:out\s+)?of|material)\b/gi, ' ')
      break
    }
  }

  // Colour extraction ("by colour black", "black colour")
  const explicitColourMatch = working.match(/\b(?:by\s+)?colou?rs?\s+(?:is\s+|as\s+)?([a-z]+)\b/i)
  if (explicitColourMatch) {
    const cand = explicitColourMatch[1].toLowerCase()
    if (DISCOVERY_COLOURS.includes(cand)) {
      colour = cand === 'gray' ? 'grey' : cand
      working = working.replace(explicitColourMatch[0], ' ')
    }
  }
  if (!colour) {
    const suffixColourMatch = working.match(/\b([a-z]+)\s+colou?rs?\b/i)
    if (suffixColourMatch && DISCOVERY_COLOURS.includes(suffixColourMatch[1].toLowerCase())) {
      const cand = suffixColourMatch[1].toLowerCase()
      colour = cand === 'gray' ? 'grey' : cand
      working = working.replace(suffixColourMatch[0], ' ')
    }
  }

  // Size extraction ("by size M", "size 32", "size UK 8", "size 2-3Y")
  const sizeMatch = working.match(/\b(?:by\s+)?sizes?\s+(uk\s*\d+|\d+\s*-\s*\d+\s*y|xxl|xl|xs|[sml]|\d{2})\b/i)
  if (sizeMatch) {
    size = sizeMatch[1].replace(/\s+/g, ' ').toUpperCase()
    working = working.replace(sizeMatch[0], ' ')
  }

  const cleanQuery = working
    .replace(/\b(?:by|for|me|all|some|available|a|an|the|products?|items?)\b/gi, ' ')
    .replace(/\b(?:of|made|thickness|worth|rupees?|rupay|mein|wala|wali|wale|please|kindly|there)\b/gi, ' ')
    .replace(/\b(?:in\s+(?:it|the\s+catalogue|the\s+catalog|catalogue|catalog)|from\s+(?:the\s+)?(?:catalogue|catalog))\b/gi, ' ')
    .replace(/\s+/g, ' ')
    .trim()

  const hasStructuredOnly = Boolean(minPrice || maxPrice || material || colour || size)
  return {
    query: cleanQuery || (hasStructuredOnly ? '' : phrase.trim()),
    minPrice,
    maxPrice,
    material,
    colour,
    size,
  }
}

function parseComparisonPlan(stripped: string, raw: string, ctx: IntentContext): ComparisonPlan | null {
  if (
    /\b(clear|reset|empty|remove\s+all)\b.*\bcompar(?:e|ison|ing)\b/.test(stripped) ||
    /^(clear compare|clear comparison|reset comparison)$/.test(stripped)
  ) {
    return { kind: 'clear' }
  }
  if (
    /\b(remove|delete|drop)\b.*\bcompar(?:e|ison|ing)\b/.test(stripped) ||
    (ctx.view === 'compare' && /\b(remove|delete)\b/.test(stripped))
  ) {
    const idx = extractOrdinalRef(
      stripped.replace(/.*?\b(?:remove|delete|drop)\s+/i, '').replace(/\s+from.*$/i, ''),
    )
    if (idx !== null) return { kind: 'remove_ordinal', index: idx }
  }
  if (
    /\b(add|put)\b.*\bcompar(?:e|ison|ing)\b/.test(stripped) ||
    /\bcompare\s+this\s+product\b/.test(stripped)
  ) {
    const idx = extractOrdinalRef(
      stripped.replace(/.*?\b(?:add|put)\s+/i, '').replace(/\s+(?:to|into).*$/i, ''),
    )
    if (idx !== null && !/\bthis\b/.test(stripped)) return { kind: 'add_ordinal', index: idx }
    return { kind: 'add_current' }
  }

  if (
    (ctx.compareCount ?? 0) >= 2 &&
    /\b(which(\s+one)?|better|best|cheaper|cheapest|expensive|costlier|price\s+difference|lighter|warranty|rating|higher\s+rated|stock|compare\s+them)\b/i.test(
      stripped,
    ) &&
    !/\bcompare\b.*\b(with|vs|versus|and)\b/i.test(stripped) &&
    !/\b(find|show)\b.*\bcompare\b/i.test(stripped)
  ) {
    return { kind: 'followup_question', question: raw }
  }

  const findAndCompareMatch = stripped.match(
    /^(?:find|search(?:\s+for)?|show(?:\s+me)?|get)\s+(.+?)\s+and\s+compare(?:\s+(?:them|both|these))?$/i,
  )
  if (findAndCompareMatch) {
    const body = findAndCompareMatch[1].trim()
    const sortByCheapest = /\b(cheapest|lowest\s+price)\b/i.test(body)
    return {
      kind: 'pool_select',
      searchPrompt: body,
      cleanQuery: body.replace(/\b(?:two|2|cheapest|available)\b/gi, '').replace(/\s+/g, ' ').trim(),
      requestedCount: 2,
      useContextFirst: /\b(?:these|those)\b/i.test(body),
      sortByCheapest,
    }
  }

  if (
    /\bcompare\s+(?:these|those|the)\s+(?:two|2|first\s+two|top\s+two)(?:\s+(?:products?|items?|options?))?\b/i.test(
      stripped,
    ) ||
    /^(compare\s+them|compare\s+these|compare\s+both|compare\s+top\s+two|compare\s+first\s+two(?:\s+products)?)$/i.test(
      stripped,
    )
  ) {
    return { kind: 'contextual_top_two' }
  }

  const dualMatch = stripped.match(/^compare\s+(?:between\s+)?(.+?)\s+(?:with|vs\.?|versus|and|aur|to)\s+(.+)$/i)
  if (dualMatch) {
    const cleanCompareTerm = (s: string) =>
      s
        .trim()
        .replace(/^(?:the|a|an)\s+/i, '')
        .replace(/\s+/g, ' ')
        .trim()
    const leftTerm = cleanCompareTerm(dualMatch[1])
    const rightTerm = cleanCompareTerm(dualMatch[2])
    if (leftTerm && rightTerm) {
      return {
        kind: 'dual_terms',
        leftTerm,
        rightTerm,
        leftOrdinal: extractOrdinalRef(leftTerm),
        rightOrdinal: extractOrdinalRef(rightTerm),
      }
    }
  }

  const poolMatch = stripped.match(/^compare\s+(.+)$/i)
  if (poolMatch) {
    const rest = poolMatch[1].trim()
    if (/\b(?:two|2|cheapest|these|those|available|under|below|above|best|top)\b/i.test(rest)) {
      const sortByCheapest = /\b(cheapest|lowest\s+price)\b/i.test(rest)
      const useContextFirst = /\b(?:these|those)\b/i.test(rest)
      return {
        kind: 'pool_select',
        searchPrompt: rest,
        cleanQuery: rest
          .replace(/\b(?:two|2|these|those|cheapest|available|best|top)\b/gi, '')
          .replace(/\s+/g, ' ')
          .trim(),
        requestedCount: 2,
        useContextFirst,
        sortByCheapest,
      }
    }
    return { kind: 'ambiguous_single', query: rest }
  }

  return null
}

/**
 * Response-Destination Decision Classifier.
 *
 * Destinations:
 * - SECTION_NAVIGATION   -> Navigate to Product Discovery / Compare Products / Home Page
 * - PRODUCT_COMPARISON   -> Populate & open Compare Products automatically
 * - POLICY_QUESTION      -> Answer inside AI Assistant chat using grounded policy.md
 * - PRODUCT_INFORMATION  -> Answer inside AI Assistant chat using verified catalogue details
 * - PRODUCT_SEARCH       -> Search & display inside Product Discovery
 * - GENERAL_QUESTION     -> Answer inside AI Assistant chat
 */
export function classifyIntent(rawText: string, ctx: IntentContext): ClassifiedIntent {
  const raw = rawText.trim()
  const norm = normalizeText(raw)

  if (!norm) {
    return { category: 'GENERAL_QUESTION', raw, normalized: norm }
  }

  const stripped = norm
    .replace(/^(?:now\s+|please\s+|could\s+you\s+|can\s+you\s+|kindly\s+|i\s+want\s+to\s+|i\s+would\s+like\s+to\s+|let.?s\s+)+/i, '')
    .replace(/(?:\s+(?:please|kindly|now))+$/i, '')
    .trim()

  if (/^(?:go\s+back|back|previous\s+page|wapas\s+jao|peeche\s+jao)$/i.test(stripped)) {
    return { category: 'SECTION_NAVIGATION', raw, normalized: norm, goBack: true }
  }

  if (/^search\s+(?:this|that|the\s+current)\s+(?:product|item)$/i.test(stripped)) {
    return { category: 'PRODUCT_SEARCH', raw, normalized: norm, targetView: 'discover', searchThisProduct: true }
  }

  if (/^(?:show\s+me\s+more\s+products?|load\s+more\s+products?|more\s+products?|aur\s+products?\s+dikhao)$/i.test(stripped)) {
    return { category: 'PRODUCT_SEARCH', raw, normalized: norm, targetView: 'discover', showMoreProducts: true }
  }

  // Generic compare page navigation ("Compare products", "Compare the products", "Open product comparison", "Mujhe products compare karne hain")
  const isGenericComparePageNav =
    /^(?:(?:open|take\s+me\s+to|go\s+to|navigate(?:\s+me)?\s+to|show(?:\s+me)?)\s+(?:the\s+)?(?:compare(?:\s+products?)?|product\s+comparison|comparison)(?:\s+section|\s+page)?|compare(?:\s+the)?\s+products?|i\s+want\s+to\s+compare(?:\s+two|\s+the)?\s+products?|mujhe\s+products?\s+compare\s+karn[ae]\s+hai[n]?|products?\s+compare\s+karn[ae]\s+hai[n]?)$/i.test(
      stripped,
    )

  // 1. Compound navigation + comparison ("Navigate to Compare Product and compare hair oil with body lotion", "Navigate to Compare Products, hair oil vs body lotion")
  const compoundCompareMatch = stripped.match(
    /^(?:(?:navigate(?:\s+me)?|take\s+me|go|switch|open|head|move)\s+(?:to\s+)?(?:the\s+)?(?:compare(?:\s+products?)?|product\s+comparison|comparison)(?:\s+section|\s+page)?(?:\s*[,.;]?\s*(?:and|then|to|for)\s+|\s*[,.;]\s+)(.+))$/i,
  )
  let cmpTarget = stripped
  if (compoundCompareMatch) {
    const tail = compoundCompareMatch[1].replace(/\s+compare\s+karo$/i, '').trim()
    cmpTarget = /^compare\b/i.test(tail) ? tail : `compare ${tail}`
  } else {
    const hinglishCompoundCompare = stripped.match(
      /^(?:(?:compare(?:\s+products?)?|comparison)(?:\s+section|\s+page)?\s+(?:kholo|pe\s+jao|mein\s+jao)\s+(?:aur\s+)?(.+?)(?:\s+compare\s+karo)?)$/i,
    )
    if (hinglishCompoundCompare) {
      const tail = hinglishCompoundCompare[1].trim()
      cmpTarget = /^compare\b/i.test(tail) ? tail : `compare ${tail}`
    }
  }
  if (!isGenericComparePageNav && /\bcompare\b/i.test(cmpTarget)) {
    const plan = parseComparisonPlan(cmpTarget, raw, ctx)
    if (plan) {
      return {
        category: 'PRODUCT_COMPARISON',
        raw,
        normalized: norm,
        targetView: 'compare',
        comparisonPlan: plan,
      }
    }
  }

  // Follow-up comparison questions ("Which one is cheaper?")
  if ((ctx.compareCount ?? 0) >= 2) {
    const followPlan = parseComparisonPlan(stripped, raw, ctx)
    if (followPlan && followPlan.kind === 'followup_question') {
      return { category: 'PRODUCT_COMPARISON', raw, normalized: norm, comparisonPlan: followPlan }
    }
  }

  // Compound Product Discovery + search ("Navigate to Product Discovery and search shampoo", "Navigate to Product Discovery search shoes", Hinglish "Product discovery kholo aur shampoo search karo")
  const compoundDiscoveryMatch = stripped.match(
    /^(?:(?:navigate(?:\s+me)?|take\s+me|go|switch|open|head|move)\s+(?:to\s+)?(?:the\s+)?(?:product\s+discovery|product\s+directory|discover|directory|(?:product\s+)?catalog(?:ue)?)(?:\s+section|\s+page)?(?:\s*[,.;]?\s*(?:and|&|then|to|for)\s+|\s*[,.;]\s+|\s+(?=(?:search|find|show|browse|look|get)\b))(.+))$/i,
  )
  if (compoundDiscoveryMatch) {
    const restSearch = compoundDiscoveryMatch[1]
      .replace(EXPLICIT_SEARCH_REGEX, '$1')
      .replace(/\s+(?:dikhao|dikhaiye|dhundo|search\s+karo)$/i, '')
      .trim()
    if (restSearch) {
      const params = extractDiscoverySearchParams(restSearch)
      return {
        category: 'PRODUCT_SEARCH',
        raw,
        normalized: norm,
        targetView: 'discover',
        searchQuery: params.query,
        searchMinPrice: params.minPrice,
        searchMaxPrice: params.maxPrice,
        searchMaterial: params.material,
        searchColour: params.colour,
        searchSize: params.size,
      }
    }
  }

  const hinglishCompoundDiscovery = stripped.match(
    /^(?:(?:product\s+discovery|product\s+directory|discover|catalogue|catalog)(?:\s+section|\s+page)?\s+(?:kholo|pe\s+jao|mein\s+jao)\s+(?:aur\s+)?(.+?)(?:\s+(?:dikhao|dikhaiye|dhundo|search\s+karo))?)$/i,
  )
  if (hinglishCompoundDiscovery) {
    const restSearch = hinglishCompoundDiscovery[1].replace(EXPLICIT_SEARCH_REGEX, '$1').trim()
    if (restSearch) {
      const params = extractDiscoverySearchParams(restSearch)
      return {
        category: 'PRODUCT_SEARCH',
        raw,
        normalized: norm,
        targetView: 'discover',
        searchQuery: params.query,
        searchMinPrice: params.minPrice,
        searchMaxPrice: params.maxPrice,
        searchMaterial: params.material,
        searchColour: params.colour,
        searchSize: params.size,
      }
    }
  }

  // Filter commands ("Filter products by colour black", "Filter products by size M", "Filter by material cotton")
  const filterCommandMatch = stripped.match(
    /^(?:filter|narrow\s+down|refine)\s+(?:(?:the\s+)?products?\s+)?(.+)$/i,
  )
  if (filterCommandMatch) {
    const params = extractDiscoverySearchParams(filterCommandMatch[1])
    return {
      category: 'PRODUCT_SEARCH',
      raw,
      normalized: norm,
      targetView: 'discover',
      searchQuery: params.query,
      searchMinPrice: params.minPrice,
      searchMaxPrice: params.maxPrice,
      searchMaterial: params.material,
      searchColour: params.colour,
      searchSize: params.size,
    }
  }

  // 2. Explicit SECTION_NAVIGATION
  const matchedSection = matchImplementedSection(stripped)
  const isNavVerb = NAV_VERB_REGEX.test(stripped) || BARE_SECTION_REGEX.test(stripped)
  if (matchedSection && (isNavVerb || /\b(section|page)\b/.test(stripped))) {
    return {
      category: 'SECTION_NAVIGATION',
      raw,
      normalized: norm,
      targetView: matchedSection,
    }
  }

  // Brand or category navigation ("Navigate to Samsung products", "Navigate to Padvi products", "Go to Footwear products")
  const navBrandOrProductsMatch = stripped.match(
    /^(?:take\s+me(?:\s+back)?\s+to|navigate(?:\s+me)?\s+to|go(?:\s+back)?\s+to|switch\s+to|visit|bring\s+me\s+to|open)\s+(?:all\s+|the\s+)?(.+?)\s+(?:products?|items?|collection|category|brand)\b/i,
  )
  if (
    navBrandOrProductsMatch &&
    !/\b(?:cart|basket|bag|checkout|orders?|order\s+history|settings|profile|account)\b/i.test(stripped)
  ) {
    const params = extractDiscoverySearchParams(navBrandOrProductsMatch[1])
    return {
      category: 'PRODUCT_SEARCH',
      raw,
      normalized: norm,
      targetView: 'discover',
      searchQuery: params.query,
      searchMinPrice: params.minPrice,
      searchMaxPrice: params.maxPrice,
      searchMaterial: params.material,
      searchColour: params.colour,
      searchSize: params.size,
    }
  }

  if (
    /^(?:take\s+me(?:\s+back)?\s+to|navigate(?:\s+me)?\s+to|go(?:\s+back)?\s+to|switch\s+to|visit|bring\s+me\s+to)\b/i.test(
      stripped,
    ) ||
    /\b(?:go\s+to|open|show)\s+(?:my\s+)?(?:cart|basket|bag|checkout|orders?|order\s+history|settings|profile|account)\b/i.test(
      stripped,
    )
  ) {
    return {
      category: 'SECTION_NAVIGATION',
      raw,
      normalized: norm,
      navigationClarify: true,
      navigationClarifyReason:
        /\b(?:cart|basket|bag|checkout|orders?|order\s+history)\b/i.test(stripped)
          ? 'NOCAP CART does not have a cart or orders page. Available sections are: Home Page, Product Discovery, Compare Products, and AI Assistant.'
          : 'Which section should I open? Available sections are: Home Page, Product Discovery, Compare Products, and AI Assistant.',
    }
  }

  // 3. Comparison list management ("add this product to comparison", "clear comparison")
  if (/\b(add|put|remove|delete|drop|clear|reset)\b.*\bcompar(?:e|ison|ing)\b/i.test(stripped)) {
    const plan = parseComparisonPlan(stripped, raw, ctx)
    if (plan) {
      return { category: 'PRODUCT_COMPARISON', raw, normalized: norm, comparisonPlan: plan }
    }
  }

  // 4. POLICY_QUESTION -> stays in AI Assistant chat
  if (
    POLICY_REGEX.test(stripped) &&
    !/\b(search(?:\s+for)?|find\s+(?:me\s+)?(?:a\s+)?products?|under\s+₹?\d)/i.test(stripped)
  ) {
    return { category: 'POLICY_QUESTION', raw, normalized: norm }
  }

  // 5. PRODUCT_INFORMATION -> stays in AI Assistant chat ("Tell me about this shampoo", "Give me specifications of this laptop")
  if (PRODUCT_INFO_REGEX.test(stripped)) {
    return { category: 'PRODUCT_INFORMATION', raw, normalized: norm }
  }

  // 6. GENERAL_QUESTION -> stays in AI Assistant chat
  if (GENERAL_APP_REGEX.test(stripped)) {
    return { category: 'GENERAL_QUESTION', raw, normalized: norm }
  }

  // 7. PRODUCT_SEARCH: In AI Navigation mode, route ALL product searches
  // ("Search shampoo", "Find shoes", "Show me hair oil", etc.) directly to Product Discovery
  // so the search bar populates automatically and results display on Product Discovery.
  const explicitDiscoverySuffix =
    /\b(?:in|on|inside|at|from|via)\s+(?:the\s+)?(?:product\s+discovery|product\s+directory|discovery|directory|product\s+catalog(?:ue)?|catalog(?:ue)?)(?:\s+section|\s+page)?\b/i
  const hinglishDiscoveryInline =
    /\b(?:product\s+discovery|product\s+directory|catalogue|catalog)\s+(?:mein|me|par|pe)\b/i

  const explicitMatch = stripped.match(EXPLICIT_SEARCH_REGEX)
  if (explicitMatch) {
    const rawTarget = explicitMatch[1]
    const cleanedTarget = rawTarget
      .replace(explicitDiscoverySuffix, ' ')
      .replace(hinglishDiscoveryInline, ' ')
      .replace(/\s+/g, ' ')
      .trim()
    const params = extractDiscoverySearchParams(cleanedTarget || rawTarget)
    return {
      category: 'PRODUCT_SEARCH',
      raw,
      normalized: norm,
      targetView: 'discover',
      searchQuery: params.query,
      searchMinPrice: params.minPrice,
      searchMaxPrice: params.maxPrice,
      searchMaterial: params.material,
      searchColour: params.colour,
      searchSize: params.size,
    }
  }

  const hinglishMatch = stripped.match(HINGLISH_SEARCH_REGEX)
  if (hinglishMatch && (!matchImplementedSection(stripped) || hinglishDiscoveryInline.test(stripped))) {
    const rawTarget = hinglishMatch[1]
    const cleanedTarget = rawTarget
      .replace(explicitDiscoverySuffix, ' ')
      .replace(hinglishDiscoveryInline, ' ')
      .replace(/\s+/g, ' ')
      .trim()
    const params = extractDiscoverySearchParams(cleanedTarget || rawTarget)
    return {
      category: 'PRODUCT_SEARCH',
      raw,
      normalized: norm,
      targetView: 'discover',
      searchQuery: params.query,
      searchMinPrice: params.minPrice,
      searchMaxPrice: params.maxPrice,
      searchMaterial: params.material,
      searchColour: params.colour,
      searchSize: params.size,
    }
  }

  if (
    ctx.view === 'discover' &&
    /^(?:clear(?:\s+search|\s+filters?)?|reset(?:\s+search|\s+filters?)?|show\s+all(?:\s+products?)?)$/i.test(stripped)
  ) {
    return {
      category: 'PRODUCT_SEARCH',
      raw,
      normalized: norm,
      targetView: 'discover',
      searchQuery: '',
    }
  }

  // If the user is already on Product Discovery and speaks a bare product/category/brand phrase
  // (e.g. "shampoo", "cotton kurti", "running shoes under 2000"), populate the search bar directly.
  if (
    ctx.view === 'discover' &&
    !/[?]$/.test(raw) &&
    !/\b(?:what|why|how|when|where|who|which|does|do|is|are|can|could|would|should|will|kya|kitna|kitne|kitni|kaunsa|kaunsi|konsa|tell|explain|describe)\b/i.test(stripped) &&
    stripped.split(/\s+/).length <= 6
  ) {
    const params = extractDiscoverySearchParams(stripped)
    return {
      category: 'PRODUCT_SEARCH',
      raw,
      normalized: norm,
      targetView: 'discover',
      searchQuery: params.query,
      searchMinPrice: params.minPrice,
      searchMaxPrice: params.maxPrice,
      searchMaterial: params.material,
      searchColour: params.colour,
      searchSize: params.size,
    }
  }

  // Fallback informational/conversational queries stay inside AI Assistant chat
  return {
    category: 'GENERAL_QUESTION',
    raw,
    normalized: norm,
  }
}
