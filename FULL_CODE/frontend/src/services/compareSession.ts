import type { CompareResponse, Product } from '../types'

export interface CompareSessionState {
  sessionId: number
  items: Product[]
  preloadedResult: CompareResponse | null
  hasViewedCompare: boolean
}

export const INITIAL_COMPARE_SESSION: CompareSessionState = {
  sessionId: 0,
  items: [],
  preloadedResult: null,
  hasViewedCompare: false,
}

export function markCompareViewEntered(state: CompareSessionState): CompareSessionState {
  if (state.items.length < 2) {
    return state
  }
  if (state.hasViewedCompare) {
    return state
  }
  return {
    ...state,
    hasViewedCompare: true,
  }
}

/**
 * When the user leaves Compare Products after viewing a completed comparison,
 * clear temporary comparison products, IDs, and results immediately so no stale
 * comparison data leaks into other sections or subsequent comparison workflows.
 */
export function markCompareViewLeft(state: CompareSessionState): CompareSessionState {
  if (!state.hasViewedCompare && state.items.length < 2) {
    return state
  }
  return {
    sessionId: state.sessionId + 1,
    items: [],
    preloadedResult: null,
    hasViewedCompare: false,
  }
}

export function applyAddToCompare(state: CompareSessionState, product: Product): CompareSessionState {
  const pid = product.product_id?.trim()
  if (!pid) return state

  if (state.items.some((x) => x.product_id === pid)) {
    return state
  }

  const nextItems = state.items.length >= 4 ? [...state.items.slice(1), product] : [...state.items, product]
  return {
    ...state,
    items: nextItems,
    preloadedResult: null,
  }
}

export function applyReplaceComparison(
  state: CompareSessionState,
  products: Product[],
  preloadedResult: CompareResponse | null = null,
): CompareSessionState {
  const valid = products.filter((p) => Boolean(p.product_id?.trim())).slice(0, 4)
  return {
    sessionId: state.sessionId + 1,
    items: valid,
    preloadedResult,
    hasViewedCompare: valid.length >= 2,
  }
}

export function applyRemoveFromCompare(state: CompareSessionState, productId: string): CompareSessionState {
  const nextItems = state.items.filter((p) => p.product_id !== productId)
  return {
    ...state,
    items: nextItems,
    preloadedResult: null,
    hasViewedCompare: nextItems.length >= 2 ? state.hasViewedCompare : false,
  }
}

export function applyClearCompare(state: CompareSessionState): CompareSessionState {
  return {
    sessionId: state.sessionId + 1,
    items: [],
    preloadedResult: null,
    hasViewedCompare: false,
  }
}
