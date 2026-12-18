import { api } from './api'
import type { ComparisonPlan } from './intentClassifier'
import type { Product } from '../types'

export interface ResolvedQueryMatches {
  term: string
  totalMatched: number
  products: Product[]
}

export type ComparisonExecutionOutcome =
  | {
      status: 'ready'
      selected: [Product, Product]
      confirmationMessage: string
      leftMatches: number
      rightMatches: number
    }
  | {
      status: 'unavailable'
      message: string
      foundProducts: Product[]
    }
  | {
      status: 'clarify'
      message: string
      candidates: Product[]
    }

function dedupeProducts(items: Product[]): Product[] {
  const seen = new Set<string>()
  const out: Product[] = []
  for (const p of items) {
    const pid = p.product_id?.trim()
    if (!pid || seen.has(pid)) continue
    seen.add(pid)
    out.push(p)
  }
  return out
}

const VARIANT_MODIFIER_REGEX =
  /\b\d+(?:\.\d+)?\s*(?:mm|cm|ml|mah|kg|gm|grams?|ltr|litres?|liters?|inch|watts?|pcs|pack|ft|l|w|g)\b/gi
const BARE_VARIANT_REGEX =
  /^(?:\d+(?:\.\d+)?\s*(?:mm|cm|ml|mah|kg|gm|grams?|ltr|litres?|liters?|inch|watts?|pcs|pack|ft|l|w|g)|black|white|blue|red|green|pink|grey|gray|silver|brown|navy|beige|orange|purple|yellow|maroon|teal|olive|gold|large|medium|small|king|queen|single|double|cotton|steel|leather|tpe|pvc|nbr)$/i

function normalizeQueryUnits(text: string): string {
  return text
    .trim()
    .replace(/\b(\d+(?:\.\d+)?)(mm|cm|ml|mah|kg|gm|grams?|ltr|litres?|liters?|inch|watts?|pcs|pack|ft|l|w)\b/gi, '$1 $2')
    .replace(/\b(\d+(?:\.\d+)?)g\b(?!\s*(?:phone|mobile|network|lte|sim|router))/gi, '$1 g')
    .replace(/\s+/g, ' ')
    .trim()
}

function summarizeAvailableVariants(products: Product[], missingTerm: string): {
  labels: string[]
  samples: Product[]
} {
  const unitKeys: Array<[string, string]> = [
    ['thickness_mm', ' mm'],
    ['sweep_mm', ' mm'],
    ['tip_mm', ' mm'],
    ['capacity_l', ' L'],
    ['volume_ml', ' ml'],
    ['capacity_ml', ' ml'],
    ['capacity_mah', ' mAh'],
    ['wattage_w', ' W'],
    ['output_w', ' W'],
    ['weight_kg', ' kg'],
    ['weight_g', ' g'],
    ['diameter_cm', ' cm'],
    ['length_ft', ' ft'],
    ['length_m', ' m'],
  ]
  const lowTerm = missingTerm.toLowerCase()
  const preferMetric = /\bmm\b/i.test(lowTerm)
    ? ['thickness_mm', 'sweep_mm', 'tip_mm']
    : /\bml\b/i.test(lowTerm)
      ? ['volume_ml', 'capacity_ml']
      : /\b(?:l|ltr|litre|litres|liter|liters)\b/i.test(lowTerm)
        ? ['capacity_l']
        : /\bmah\b/i.test(lowTerm)
          ? ['capacity_mah']
          : /\bw|watt/i.test(lowTerm)
            ? ['wattage_w', 'output_w']
            : /\bkg\b/i.test(lowTerm)
              ? ['weight_kg']
              : /\bg|gm|grams?\b/i.test(lowTerm)
                ? ['weight_g']
                : []

  const seen = new Set<string>()
  const labels: string[] = []
  const samples: Product[] = []

  const scanKeys = preferMetric.length > 0 ? unitKeys.filter(([k]) => preferMetric.includes(k)) : unitKeys
  for (const [attrKey, suffix] of scanKeys) {
    for (const p of products) {
      const val = p.attributes?.[attrKey]
      if (val !== undefined && val !== null && val !== '') {
        const lbl = `${val}${suffix}`
        if (!seen.has(lbl)) {
          seen.add(lbl)
          labels.push(lbl)
          samples.push(p)
        }
      }
    }
  }

  if (labels.length === 0) {
    for (const p of products) {
      const col = p.attributes?.colour
      if (typeof col === 'string' && col && !seen.has(col.toLowerCase())) {
        seen.add(col.toLowerCase())
        labels.push(col)
        samples.push(p)
      }
    }
  }

  return { labels: labels.slice(0, 6), samples: samples.slice(0, 4) }
}

/**
 * Dynamically queries the real catalogue across all categories using:
 * 1) Direct attribute/keyword search (/api/products/search) + singular fallback for plurals
 * 2) Grounded natural-language + synonym + budget retrieval (/api/chat) when needed
 * Never invents products or hardcodes category logic.
 */
async function resolveDynamicMatches(
  term: string,
  options?: { sortBy?: string; requireFullNL?: boolean; limit?: number; signal?: AbortSignal },
): Promise<ResolvedQueryMatches> {
  const trimmed = normalizeQueryUnits(term)
  const fetchLimit = options?.limit ?? 8
  if (!trimmed) {
    return { term, totalMatched: 0, products: [] }
  }

  if (!options?.requireFullNL) {
    try {
      const searchRes = await api.searchProducts(
        {
          query: trimmed,
          sort_by: options?.sortBy || 'relevance',
          limit: fetchLimit,
        },
        options?.signal,
      )
      const clean = dedupeProducts(searchRes.items || [])
      if (clean.length > 0) {
        return {
          term: trimmed,
          totalMatched: searchRes.total || clean.length,
          products: clean,
        }
      }
      // Single-hop singular retry only when plural query returned 0 matches
      const singular =
        /es$/i.test(trimmed) && trimmed.length > 4
          ? trimmed.slice(0, -2)
          : /s$/i.test(trimmed) && !/ss$/i.test(trimmed) && trimmed.length > 3
            ? trimmed.slice(0, -1)
            : null
      if (singular) {
        const retryRes = await api.searchProducts(
          {
            query: singular,
            sort_by: options?.sortBy || 'relevance',
            limit: fetchLimit,
          },
          options?.signal,
        )
        const retryClean = dedupeProducts(retryRes.items || [])
        if (retryClean.length > 0) {
          return {
            term: singular,
            totalMatched: retryRes.total || retryClean.length,
            products: retryClean,
          }
        }
      }
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') throw err
      // fall through to grounded NL search
    }
  }

  try {
    const nlRes = await api.sendChat(
      {
        message: `Find ${trimmed}`,
        reset_context: true,
      },
      options?.signal,
    )
    const clean = dedupeProducts(nlRes.products || [])
    return {
      term: trimmed,
      totalMatched: clean.length,
      products: clean,
    }
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') throw err
    return { term: trimmed, totalMatched: 0, products: [] }
  }
}

export async function executeDynamicComparisonPlan(
  plan: ComparisonPlan,
  ctx: {
    contextProducts: Product[]
    compareList: Product[]
    inspectedProduct: Product | null
    signal?: AbortSignal
  },
): Promise<ComparisonExecutionOutcome> {
  // 1. Contextual top two ("Compare these two products")
  if (plan.kind === 'contextual_top_two') {
    const pool = dedupeProducts(ctx.contextProducts)
    if (pool.length >= 2) {
      const first = pool[0]
      const second = pool[1]
      return {
        status: 'ready',
        selected: [first, second],
        leftMatches: 1,
        rightMatches: 1,
        confirmationMessage: `Opening Compare Products with ${first.title} (${first.product_id}, ₹${first.price_inr.toLocaleString('en-IN')}) and ${second.title} (${second.product_id}, ₹${second.price_inr.toLocaleString('en-IN')}).`,
      }
    }
    if (ctx.compareList.length >= 2) {
      const [first, second] = ctx.compareList
      return {
        status: 'ready',
        selected: [first, second],
        leftMatches: 1,
        rightMatches: 1,
        confirmationMessage: `Showing Compare Products for ${first.title} (${first.product_id}) and ${second.title} (${second.product_id}).`,
      }
    }
    return {
      status: 'clarify',
      candidates: pool,
      message:
        'Please search for products first (for example, "Find blue jeans" or "Compare blue jeans with black jeans") so I know which products to compare.',
    }
  }

  // 2. Dual terms ("Compare blue jeans with black jeans", "Compare Samsung and OnePlus phones", "Compare yoga mat 4mm and 6mm")
  if (plan.kind === 'dual_terms') {
    const leftNorm = normalizeQueryUnits(plan.leftTerm)
    const rightNorm = normalizeQueryUnits(plan.rightTerm)
    let effectiveLeft = leftNorm
    let effectiveRight = rightNorm

    if (plan.leftOrdinal === null && plan.rightOrdinal === null) {
      const leftBase = leftNorm.replace(VARIANT_MODIFIER_REGEX, '').replace(/\s+/g, ' ').trim()
      const rightBase = rightNorm.replace(VARIANT_MODIFIER_REGEX, '').replace(/\s+/g, ' ').trim()
      if (BARE_VARIANT_REGEX.test(rightNorm) && leftBase) {
        effectiveRight = `${leftBase} ${rightNorm}`.trim()
      } else if (BARE_VARIANT_REGEX.test(leftNorm) && rightBase) {
        effectiveLeft = `${rightBase} ${leftNorm}`.trim()
      }
    }

    const resolveSide = async (ordinal: number | null, term: string): Promise<ResolvedQueryMatches> => {
      if (ordinal !== null) {
        const pool = dedupeProducts(ctx.contextProducts)
        const idx = ordinal === -1 ? pool.length - 1 : ordinal
        const picked = pool[idx]
        return picked
          ? { term, totalMatched: 1, products: [picked] }
          : { term, totalMatched: 0, products: [] }
      }
      return resolveDynamicMatches(term, { signal: ctx.signal })
    }

    const [leftPool, rightPool] = await Promise.all([
      resolveSide(plan.leftOrdinal, effectiveLeft),
      resolveSide(plan.rightOrdinal, effectiveRight),
    ])

    const missingTerms: string[] = []
    if (leftPool.products.length === 0) missingTerms.push(effectiveLeft)
    if (rightPool.products.length === 0) missingTerms.push(effectiveRight)

    if (missingTerms.length > 0) {
      const found = [...leftPool.products.slice(0, 2), ...rightPool.products.slice(0, 2)]
      // Inspect whether a base product exists when a specific variant (e.g. "5 mm") is absent
      const variantDetails: string[] = []
      const suggestedSamples: Product[] = [...found]
      for (const mTerm of missingTerms) {
        const baseTerm = mTerm.replace(VARIANT_MODIFIER_REGEX, '').replace(/\s+/g, ' ').trim()
        if (baseTerm && baseTerm.toLowerCase() !== mTerm.toLowerCase()) {
          const baseRes = await resolveDynamicMatches(baseTerm, { limit: 40, signal: ctx.signal })
          if (baseRes.products.length > 0) {
            const { labels, samples } = summarizeAvailableVariants(baseRes.products, mTerm)
            for (const sp of samples) {
              if (!suggestedSamples.some((x) => x.product_id === sp.product_id)) {
                suggestedSamples.push(sp)
              }
            }
            if (labels.length > 0) {
              variantDetails.push(
                `"${mTerm}" is not available in our verified catalogue (available "${baseTerm}" variants: ${labels.join(', ')})`,
              )
            } else {
              variantDetails.push(`no verified "${mTerm}" variant was found for "${baseTerm}"`)
            }
          }
        }
      }

      if (variantDetails.length > 0) {
        return {
          status: 'clarify',
          candidates: dedupeProducts(suggestedSamples).slice(0, 6),
          message: `I searched our verified catalogue: ${variantDetails.join('; ')}. Choose two verified variants from the options below to compare.`,
        }
      }

      return {
        status: 'unavailable',
        foundProducts: found,
        message: `I searched our verified catalogue, and ${missingTerms.map((t) => `"${t}"`).join(' and ')} could not be found. No products were added for comparison because only verified catalogue items can be compared.`,
      }
    }

    const leftPick = leftPool.products[0]
    let rightPick = rightPool.products.find((p) => p.product_id !== leftPick.product_id) || rightPool.products[0]
    if (!rightPick || rightPick.product_id === leftPick.product_id) {
      return {
        status: 'clarify',
        candidates: dedupeProducts([...leftPool.products, ...rightPool.products]).slice(0, 6),
        message: `Both terms resolved to the same SKU (${leftPick.title}). Please specify two distinct products to compare.`,
      }
    }

    const multiNote =
      leftPool.totalMatched > 1 || rightPool.totalMatched > 1
        ? `\n\nMatched ${leftPool.totalMatched} option(s) for "${plan.leftTerm}" and ${rightPool.totalMatched} option(s) for "${plan.rightTerm}" — auto-selected the top-ranked verified matches. Ask to swap any SKU if you meant another variant.`
        : ''

    return {
      status: 'ready',
      selected: [leftPick, rightPick],
      leftMatches: leftPool.totalMatched,
      rightMatches: rightPool.totalMatched,
      confirmationMessage: `Opened Compare Products and compared:\n• ${leftPick.title} (${leftPick.product_id}) — ₹${leftPick.price_inr.toLocaleString('en-IN')}\n• ${rightPick.title} (${rightPick.product_id}) — ₹${rightPick.price_inr.toLocaleString('en-IN')}${multiNote}`,
    }
  }

  // 3. Pool selection ("Find two laptops under ₹60,000 and compare them", "Compare these two headphones", "Compare two kettles")
  if (plan.kind === 'pool_select') {
    if (plan.useContextFirst) {
      const ctxPool = dedupeProducts(ctx.contextProducts)
      if (ctxPool.length >= 2) {
        const [a, b] = ctxPool
        return {
          status: 'ready',
          selected: [a, b],
          leftMatches: ctxPool.length,
          rightMatches: ctxPool.length,
          confirmationMessage: `Opened Compare Products with ${a.title} (${a.product_id}, ₹${a.price_inr.toLocaleString('en-IN')}) and ${b.title} (${b.product_id}, ₹${b.price_inr.toLocaleString('en-IN')}).`,
        }
      }
    }

    const hasConstraint = /\b(under|below|above|over|between|cheapest|budget|with)\b|₹|\d/i.test(plan.searchPrompt)
    let res = await resolveDynamicMatches(plan.searchPrompt, {
      sortBy: plan.sortByCheapest ? 'price_asc' : 'relevance',
      requireFullNL: hasConstraint,
    })

    if (res.products.length === 0 && plan.cleanQuery && plan.cleanQuery !== plan.searchPrompt) {
      res = await resolveDynamicMatches(plan.cleanQuery, {
        sortBy: plan.sortByCheapest ? 'price_asc' : 'relevance',
      })
    }

    if (plan.sortByCheapest && res.products.length >= 2) {
      res = {
        ...res,
        products: [...res.products].sort((a, b) => a.price_inr - b.price_inr),
      }
    }

    if (res.products.length === 0) {
      return {
        status: 'unavailable',
        foundProducts: [],
        message: `I searched our verified catalogue for "${plan.searchPrompt}", and no matching products could be found.`,
      }
    }

    if (res.products.length === 1) {
      return {
        status: 'clarify',
        candidates: res.products,
        message: `Only 1 matching product was found for "${plan.searchPrompt}": ${res.products[0].title} (${res.products[0].product_id}). Specify a second product to compare it with.`,
      }
    }

    const [a, b] = res.products
    return {
      status: 'ready',
      selected: [a, b],
      leftMatches: res.totalMatched,
      rightMatches: res.totalMatched,
      confirmationMessage: `Found ${res.totalMatched} matching items and opened Compare Products with:\n• ${a.title} (${a.product_id}) — ₹${a.price_inr.toLocaleString('en-IN')}\n• ${b.title} (${b.product_id}) — ₹${b.price_inr.toLocaleString('en-IN')}`,
    }
  }

  // 4. Ambiguous single category/product ("Compare jeans", "Compare headphones")
  if (plan.kind === 'ambiguous_single') {
    const res = await resolveDynamicMatches(plan.query)
    if (res.products.length === 0) {
      return {
        status: 'unavailable',
        foundProducts: [],
        message: `I could not find "${plan.query}" in our verified catalogue.`,
      }
    }
    return {
      status: 'clarify',
      candidates: res.products.slice(0, 6),
      message: `Multiple matching products exist for "${plan.query}". Which two would you like to compare? You can say "Compare the first one with the second one" or specify two items (e.g. "Compare blue jeans with black jeans").`,
    }
  }

  return {
    status: 'clarify',
    candidates: [],
    message: 'Tell me which two products you want to compare.',
  }
}

/**
 * Deterministic price / rating answer helper over an active comparison list.
 */
export function answerComparisonFollowUp(question: string, compareList: Product[]): string | null {
  if (compareList.length < 2) return null
  const q = question.toLowerCase()

  if (/\b(cheaper|cheapest|lowest\s+price|less\s+expensive|price|expensive|costlier)\b/i.test(q)) {
    const sorted = [...compareList].sort((a, b) => a.price_inr - b.price_inr)
    const cheapest = sorted[0]
    const priciest = sorted[sorted.length - 1]
    if (cheapest.price_inr === priciest.price_inr) {
      const list = compareList.map((p) => `${p.title} (${p.product_id}) at ₹${p.price_inr.toLocaleString('en-IN')}`).join(' and ')
      return `Both compared products have the same verified price: ${list}.`
    }
    const diff = priciest.price_inr - cheapest.price_inr
    const wantExpensive = /\b(more\s+expensive|costlier|most\s+expensive|highest\s+price)\b/i.test(q)
    const target = wantExpensive ? priciest : cheapest
    const others = compareList
      .filter((p) => p.product_id !== target.product_id)
      .map((p) => `${p.title} (${p.product_id}) at ₹${p.price_inr.toLocaleString('en-IN')}`)
      .join(', ')
    return `${target.title} (${target.product_id}) is ${wantExpensive ? 'more expensive' : 'cheaper'} at ₹${target.price_inr.toLocaleString('en-IN')} compared to ${others} (a difference of ₹${diff.toLocaleString('en-IN')}).`
  }

  return null
}

/**
 * Resolves a Product Discovery search string, falling back cleanly from plural ("shampoos")
 * to singular ("shampoo") only when exact plural query returns 0 results in catalogue search.
 */
export async function resolveDiscoveryQueryTerm(rawQuery: string): Promise<string> {
  const q = rawQuery.trim()
  if (!q) return q
  try {
    const exact = await api.searchProducts({ query: q, limit: 1 })
    if ((exact.total || 0) > 0) return q
    const candidates: string[] = []
    if (/es$/i.test(q) && q.length > 4) candidates.push(q.slice(0, -2))
    if (/s$/i.test(q) && !/ss$/i.test(q) && q.length > 3) candidates.push(q.slice(0, -1))
    for (const alt of candidates) {
      const altRes = await api.searchProducts({ query: alt, limit: 1 })
      if ((altRes.total || 0) > 0) return alt
    }
  } catch {
    // ignore network check failure and use original term
  }
  return q
}
