import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { api } from '../services/api'
import {
  answerComparisonFollowUp,
  executeDynamicComparisonPlan,
} from '../services/actionExecutor'
import { classifyIntent } from '../services/intentClassifier'
import {
  applyAddToCompare,
  applyClearCompare,
  applyRemoveFromCompare,
  applyReplaceComparison,
  INITIAL_COMPARE_SESSION,
  markCompareViewEntered,
  markCompareViewLeft,
  type CompareSessionState,
} from '../services/compareSession'
import {
  NavVoiceController,
  type NavVoiceLang,
  type NavVoiceSnapshot,
  type NavVoiceState,
} from '../services/navVoiceController'
import type {
  AppView,
  ChatMessageItem,
  ChatResponse,
  CompareResponse,
  ConversationState,
  ConversationSummary,
  Product,
  ProductSearchResponse,
  SystemHealth,
} from '../types'

export type { NavVoiceLang, NavVoiceState }

export interface DiscoveryVoiceCommand {
  query?: string
  category?: string
  subCategory?: string
  brand?: string
  material?: string
  colour?: string
  size?: string
  minPrice?: string
  maxPrice?: string
  sortBy?: 'relevance' | 'price_asc' | 'price_desc' | 'rating_desc'
  reset?: boolean
  preloadedResponse?: ProductSearchResponse
  nonce: number
}

interface AppContextValue {
  view: AppView
  setView: (v: AppView) => void
  health: SystemHealth | null
  refreshHealth: () => Promise<void>

  // Chat state (original grounded conversation & policy Q&A flow)
  conversationId: string | null
  messages: ChatMessageItem[]
  convState: ConversationState | null
  chatLoading: boolean
  chatError: string | null
  conversations: ConversationSummary[]

  // AI Navigation mode & 5-state voice manager
  aiNavigationEnabled: boolean
  navVoiceState: NavVoiceState
  navVoiceStatusText: string
  navVoiceActive: boolean
  navVoiceLang: NavVoiceLang
  navVoiceTranscript: string
  navVoiceFeedback: string | null
  navVoiceError: string | null
  toggleAiNavigation: () => void
  retryAiNavigationVoice: () => void
  setAiNavigationOff: () => void
  toggleNavVoiceLang: () => void
  refreshConversations: () => Promise<void>
  startNewChat: () => void
  loadConversation: (cid: string) => Promise<void>
  submitChatQuery: (text: string, opts?: { selectedProductId?: string; resetContext?: boolean }) => Promise<void>

  // Product modal, Discovery & Comparison state
  inspectedProduct: Product | null
  setInspectedProduct: (p: Product | null) => void
  discoveryResults: Product[]
  setDiscoveryResults: (items: Product[]) => void
  discoveryCommand: DiscoveryVoiceCommand | null
  triggerDiscoveryCommand: (cmd: Omit<DiscoveryVoiceCommand, 'nonce'>) => void
  compareSessionId: number
  compareList: Product[]
  preloadedCompareResult: CompareResponse | null
  setCompareProducts: (items: Product[], preloadedResult?: CompareResponse | null) => void
  addToCompare: (p: Product) => void
  removeFromCompare: (productId: string) => void
  clearCompare: () => void
  askAboutProduct: (p: Product) => void
}

const WELCOME_MSG: ChatMessageItem = {
  id: 'welcome',
  role: 'assistant',
  text:
    "Hey! Welcome to NOCAP CART.\n\nI'm here to help you discover products, compare specifications, understand prices and check shopping policies.\n\nAsk me anything. I'll verify the information before answering.",
}

const SECTION_LABELS: Record<AppView, string> = {
  landing: 'Home Page',
  discover: 'Product Discovery',
  compare: 'Compare Products',
  chat: 'AI Assistant',
}

const INITIAL_NAV_VOICE_SNAPSHOT: NavVoiceSnapshot = {
  state: 'IDLE',
  statusText: '',
  transcript: '',
  error: null,
  lang: 'en-IN',
}

const AppContext = createContext<AppContextValue | undefined>(undefined)

const VALID_VIEWS: AppView[] = ['landing', 'discover', 'compare', 'chat']

function loadPersistedView(): AppView {
  try {
    const saved = typeof window !== 'undefined' ? window.sessionStorage.getItem('nocap:active_view') : null
    if (saved && VALID_VIEWS.includes(saved as AppView)) {
      return saved as AppView
    }
  } catch {
    // ignore storage access issues
  }
  return 'landing'
}

export const AppProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [view, setViewRaw] = useState<AppView>(() => loadPersistedView())
  const viewRef = useRef<AppView>(view)
  viewRef.current = view

  const [health, setHealth] = useState<SystemHealth | null>(null)

  const [conversationId, setConversationId] = useState<string | null>(null)
  const [messages, setMessages] = useState<ChatMessageItem[]>([WELCOME_MSG])
  const [convState, setConvState] = useState<ConversationState | null>(null)
  const [chatLoading, setChatLoading] = useState(false)
  const [chatError, setChatError] = useState<string | null>(null)
  const [conversations, setConversations] = useState<ConversationSummary[]>([])

  const [aiNavigationEnabled, setAiNavigationEnabled] = useState(false)
  const [navVoiceSnap, setNavVoiceSnap] = useState<NavVoiceSnapshot>(INITIAL_NAV_VOICE_SNAPSHOT)
  const [navVoiceFeedback, setNavVoiceFeedback] = useState<string | null>(null)

  const [inspectedProduct, setInspectedProduct] = useState<Product | null>(null)
  const [discoveryResults, setDiscoveryResults] = useState<Product[]>([])
  const [discoveryCommand, setDiscoveryCommand] = useState<DiscoveryVoiceCommand | null>(null)
  const [compareSession, setCompareSession] = useState<CompareSessionState>(INITIAL_COMPARE_SESSION)
  const compareRequestSeqRef = useRef(0)

  const prevViewRef = useRef<AppView>('chat')

  const setView = useCallback((nextView: AppView) => {
    const prevView = viewRef.current
    if (prevView !== nextView) {
      prevViewRef.current = prevView
    }
    if (prevView === 'compare' && nextView !== 'compare') {
      setCompareSession((prev) => markCompareViewLeft(prev))
    } else if (nextView === 'compare') {
      setCompareSession((prev) => markCompareViewEntered(prev))
    }
    viewRef.current = nextView
    setViewRaw(nextView)
    try {
      window.sessionStorage.setItem('nocap:active_view', nextView)
    } catch {
      // ignore storage issues
    }
  }, [])

  const navWantedRef = useRef(false)
  const navControllerRef = useRef<NavVoiceController | null>(null)
  const voiceActionAbortRef = useRef<AbortController | null>(null)
  const crossPageContextRef = useRef<{ productIds: string[]; query: string }>({ productIds: [], query: '' })
  const executionStageCbRef = useRef<((text: string) => void) | null>(null)

  const setDiscoveryResultsWithContext = useCallback((items: Product[]) => {
    setDiscoveryResults(items)
    const pids = items.map((p) => p.product_id).filter((id): id is string => Boolean(id && id.trim()))
    if (pids.length > 0) {
      crossPageContextRef.current = {
        productIds: pids.slice(0, 12),
        query: crossPageContextRef.current.query,
      }
    }
  }, [])

  const setInspectedProductWithContext = useCallback((p: Product | null) => {
    setInspectedProduct(p)
    if (p?.product_id) {
      crossPageContextRef.current = {
        productIds: [p.product_id],
        query: p.title,
      }
    }
  }, [])

  const triggerDiscoveryCommand = useCallback((cmd: Omit<DiscoveryVoiceCommand, 'nonce'>) => {
    setDiscoveryCommand({ ...cmd, nonce: Date.now() + Math.random() })
  }, [])

  const refreshHealth = useCallback(async () => {
    try {
      const data = await api.getHealth()
      setHealth(data)
    } catch {
      setHealth(null)
    }
  }, [])

  const refreshConversations = useCallback(async () => {
    try {
      const data = await api.listConversations()
      setConversations(data.items || [])
    } catch {
      // ignore on boot
    }
  }, [])

  useEffect(() => {
    refreshHealth()
    refreshConversations()
  }, [refreshHealth, refreshConversations])

  const startNewChat = useCallback(() => {
    setConversationId(null)
    setConvState(null)
    setMessages([WELCOME_MSG])
    setChatError(null)
    crossPageContextRef.current = { productIds: [], query: '' }
    setView('chat')
  }, [])

  const loadConversation = useCallback(async (cid: string) => {
    setChatLoading(true)
    setChatError(null)
    setView('chat')
    try {
      const detail = await api.getConversation(cid)
      setConversationId(detail.conversation_id)
      setConvState(detail.state as unknown as ConversationState)

      const loaded: ChatMessageItem[] = [WELCOME_MSG]
      for (const m of detail.messages) {
        if (m.role === 'user') {
          loaded.push({
            id: `u-${loaded.length}`,
            role: 'user',
            text: String(m.message_text || ''),
            created_at: m.created_at ? String(m.created_at) : undefined,
          })
        } else {
          const ev = (m.evidence || {}) as ChatResponse['evidence']
          const resp: ChatResponse = {
            conversation_id: detail.conversation_id,
            turn_number: Number(m.turn_number || 1),
            action: (m.action as ChatResponse['action']) || 'answer',
            question_kind: ev.question_kind || 'product',
            answer_text: String(m.message_text || ''),
            cited_product_ids: (m.cited_product_ids as string[]) || [],
            cited_policy_sections: (m.cited_policy_sections as string[]) || [],
            stated_prices: (m.stated_prices as ChatResponse['stated_prices']) || [],
            stated_facts: (m.stated_facts as ChatResponse['stated_facts']) || [],
            products: ev.cited_products || [],
            clarification_options: (m.clarification_options as ChatResponse['clarification_options']) || [],
            evidence: ev,
            state: detail.state as unknown as ConversationState,
            latency_ms: Number(m.latency_ms || 0),
            tokens_in: Number(m.tokens_in || 0),
            tokens_out: Number(m.tokens_out || 0),
          }
          loaded.push({
            id: `a-${loaded.length}`,
            role: 'assistant',
            text: resp.answer_text,
            created_at: m.created_at ? String(m.created_at) : undefined,
            response: resp,
          })
        }
      }
      setMessages(loaded)
    } catch (err) {
      setChatError(err instanceof Error ? err.message : 'Failed to load conversation.')
    } finally {
      setChatLoading(false)
    }
  }, [])

  const setCompareProducts = useCallback(
    (items: Product[], preloadedResult: CompareResponse | null = null) => {
      compareRequestSeqRef.current += 1
      setCompareSession((prev) => applyReplaceComparison(prev, items, preloadedResult))
    },
    [],
  )

  const addToCompare = useCallback((p: Product) => {
    setCompareSession((prev) => applyAddToCompare(prev, p))
  }, [])

  const removeFromCompare = useCallback((productId: string) => {
    setCompareSession((prev) => applyRemoveFromCompare(prev, productId))
  }, [])

  const clearCompare = useCallback(() => {
    compareRequestSeqRef.current += 1
    setCompareSession((prev) => applyClearCompare(prev))
  }, [])

  const latestRef = useRef({
    view,
    messages,
    conversationId,
    convState,
    compareList: compareSession.items,
    discoveryResults,
    inspectedProduct,
    aiNavigationEnabled,
  })

  latestRef.current = {
    view,
    messages,
    conversationId,
    convState,
    compareList: compareSession.items,
    discoveryResults,
    inspectedProduct,
    aiNavigationEnabled,
  }

  const getContextProducts = (): Product[] => {
    const msgs = latestRef.current.messages
    for (let i = msgs.length - 1; i >= 0; i -= 1) {
      const prods = msgs[i].response?.products
      if (prods && prods.length > 0) return prods
    }
    return latestRef.current.discoveryResults
  }

  const appendLocalTurn = useCallback((userText: string, assistantText: string, response?: ChatResponse) => {
    const ts = Date.now()
    setMessages((prev) => [
      ...prev,
      { id: `u-${ts}`, role: 'user', text: userText },
      { id: `a-${ts + 1}`, role: 'assistant', text: assistantText, response },
    ])
  }, [])

  const sendBackendChat = useCallback(
    async (trimmed: string, opts?: { selectedProductId?: string; resetContext?: boolean }) => {
      setView('chat')
      setChatError(null)

      const userMsg: ChatMessageItem = {
        id: `u-${Date.now()}`,
        role: 'user',
        text: trimmed,
      }
      setMessages((prev) => [...prev, userMsg])
      setChatLoading(true)

      try {
        const ctxIds = opts?.resetContext ? [] : crossPageContextRef.current.productIds
        const ctxQuery = opts?.resetContext ? '' : crossPageContextRef.current.query
        const res = await api.sendChat({
          message: trimmed,
          conversation_id: opts?.resetContext ? null : latestRef.current.conversationId,
          selected_product_id: opts?.selectedProductId || null,
          context_product_ids: ctxIds.length > 0 ? ctxIds : null,
          context_query: ctxQuery || null,
          reset_context: Boolean(opts?.resetContext),
        })
        setConversationId(res.conversation_id)
        setConvState(res.state)
        setMessages((prev) => [
          ...prev,
          {
            id: `a-${Date.now()}`,
            role: 'assistant',
            text: res.answer_text,
            response: res,
          },
        ])
        executionStageCbRef.current?.('Answer ready')
        setNavVoiceFeedback(res.answer_text.split('\n')[0])
        refreshConversations()
      } catch (err) {
        setChatError(err instanceof Error ? err.message : 'Unable to reach NOCAP CART backend.')
      } finally {
        setChatLoading(false)
      }
    },
    [refreshConversations],
  )

  const setAiNavigationOff = useCallback(() => {
    navWantedRef.current = false
    setAiNavigationEnabled(false)
    setNavVoiceFeedback(null)
    navControllerRef.current?.stop()
  }, [])

  const submitChatQuery = useCallback(
    async (text: string, opts?: { selectedProductId?: string; resetContext?: boolean }) => {
      const trimmed = text.trim()
      if (!trimmed) return

      const st = latestRef.current

      // Original AI Assistant workflow when AI Navigation is OFF (or SKU-scoped click)
      if (!st.aiNavigationEnabled || opts?.selectedProductId) {
        await sendBackendChat(trimmed, opts)
        return
      }

      if (
        /^(?:stop\s+navigation|stop\s+listening|turn\s+off\s+ai\s+navigation|disable\s+navigation)$/i.test(
          trimmed.replace(/[.!?]+$/, ''),
        )
      ) {
        setAiNavigationOff()
        setNavVoiceFeedback('AI Navigation stopped.')
        return
      }

      const intent = classifyIntent(trimmed, {
        view: st.view,
        hasInspectedProduct: Boolean(st.inspectedProduct),
        compareCount: st.compareList.length,
      })

      // 1. SECTION_NAVIGATION -> execute actual frontend navigation & verify
      if (intent.category === 'SECTION_NAVIGATION') {
        if (intent.goBack) {
          const target = prevViewRef.current !== st.view ? prevViewRef.current : 'chat'
          executionStageCbRef.current?.(`Returning to ${SECTION_LABELS[target]}...`)
          setInspectedProduct(null)
          setView(target)
          const backMsg = `Returned to ${SECTION_LABELS[target]}.`
          appendLocalTurn(trimmed, backMsg)
          setNavVoiceFeedback(backMsg)
          return
        }
        if (intent.targetView) {
          executionStageCbRef.current?.(
            intent.targetView === 'chat' ? 'Returning to AI Assistant...' : `Opening ${SECTION_LABELS[intent.targetView]}...`,
          )
          setInspectedProduct(null)
          if (intent.targetView === 'discover') {
            triggerDiscoveryCommand({ query: '', reset: true })
          }
          setView(intent.targetView)
          const confirmMsg =
            intent.targetView === 'compare' && st.compareList.length < 2
              ? 'Opened Compare Products. Pick two products from Product Discovery or say e.g. "Compare blue jeans with black jeans".'
              : `Opened ${SECTION_LABELS[intent.targetView]}.`
          appendLocalTurn(trimmed, confirmMsg)
          setNavVoiceFeedback(confirmMsg)
          return
        }
        const clarifyMsg =
          intent.navigationClarifyReason ||
          'Which section should I open? Available sections are Home Page, Product Discovery, Compare Products, and AI Assistant.'
        appendLocalTurn(trimmed, clarifyMsg)
        setNavVoiceFeedback(clarifyMsg)
        return
      }

      // 2. PRODUCT_SEARCH -> populate Product Discovery search bar/filters and display matching products on Product Discovery
      const hasFilterConstraint = Boolean(
        intent.searchMinPrice ||
          intent.searchMaxPrice ||
          intent.searchCategory ||
          intent.searchSubCategory ||
          intent.searchBrand ||
          intent.searchMaterial ||
          intent.searchColour ||
          intent.searchSize,
      )

      if (
        intent.category === 'PRODUCT_SEARCH' &&
        intent.targetView === 'discover' &&
        intent.searchQuery === '' &&
        !hasFilterConstraint
      ) {
        triggerDiscoveryCommand({ query: '', reset: true })
        setView('discover')
        const clearedMsg = 'Cleared search and showing all products in Product Discovery.'
        appendLocalTurn(trimmed, clearedMsg)
        setNavVoiceFeedback(clearedMsg)
        return
      }

      if (intent.category === 'PRODUCT_SEARCH' && intent.targetView === 'chat') {
        executionStageCbRef.current?.(`Searching ${intent.searchQuery || 'catalogue'} in AI Assistant...`)
        await sendBackendChat(trimmed, opts)
        return
      }

      if (
        intent.category === 'PRODUCT_SEARCH' &&
        (intent.searchQuery || hasFilterConstraint || intent.searchThisProduct || intent.showMoreProducts)
      ) {
        let effectiveQuery = (intent.searchQuery || '').trim()
        if (intent.searchThisProduct) {
          const activeProd = st.inspectedProduct || st.discoveryResults[0]
          effectiveQuery = activeProd?.sub_category || activeProd?.title || crossPageContextRef.current.query || ''
          if (!effectiveQuery) {
            const msg = 'No active product is selected to search. Name a product (for example, "Search shampoo").'
            appendLocalTurn(trimmed, msg)
            setNavVoiceFeedback(msg)
            return
          }
        } else if (intent.showMoreProducts) {
          effectiveQuery = crossPageContextRef.current.query || ''
          setView('discover')
          const msg = effectiveQuery
            ? `Showing verified results for "${effectiveQuery}" in Product Discovery.`
            : 'Opened Product Discovery to browse all 5,000 catalogue products.'
          appendLocalTurn(trimmed, msg)
          setNavVoiceFeedback(msg)
          return
        }

        voiceActionAbortRef.current?.abort()
        const abortCtrl = new AbortController()
        voiceActionAbortRef.current = abortCtrl

        setInspectedProduct(null)
        setChatLoading(true)
        setChatError(null)
        const stageLabel = effectiveQuery || [intent.searchColour, intent.searchSize, intent.searchMaterial].filter(Boolean).join(' ') || 'catalogue'
        executionStageCbRef.current?.(`Searching ${stageLabel}...`)
        setNavVoiceFeedback(`Searching ${stageLabel}...`)

        try {
          const minPriceNum = intent.searchMinPrice ? Number(intent.searchMinPrice) : null
          const maxPriceNum = intent.searchMaxPrice ? Number(intent.searchMaxPrice) : null
          const minP = minPriceNum !== null && !Number.isNaN(minPriceNum) ? minPriceNum : null
          const maxP = maxPriceNum !== null && !Number.isNaN(maxPriceNum) ? maxPriceNum : null

          let resolvedQuery = effectiveQuery
          let searchRes = await api.searchProducts(
            {
              query: resolvedQuery,
              category: intent.searchCategory || null,
              sub_category: intent.searchSubCategory || null,
              brand: intent.searchBrand || null,
              material: intent.searchMaterial || null,
              colour: intent.searchColour || null,
              size: intent.searchSize || null,
              min_price: minP,
              max_price: maxP,
              sort_by: 'relevance',
              limit: 18,
              offset: 0,
            },
            abortCtrl.signal,
          )

          if ((searchRes.total || 0) === 0 && resolvedQuery) {
            const singular =
              /es$/i.test(resolvedQuery) && resolvedQuery.length > 4
                ? resolvedQuery.slice(0, -2)
                : /s$/i.test(resolvedQuery) && !/ss$/i.test(resolvedQuery) && resolvedQuery.length > 3
                  ? resolvedQuery.slice(0, -1)
                  : null
            if (singular) {
              const altRes = await api.searchProducts(
                {
                  query: singular,
                  category: intent.searchCategory || null,
                  sub_category: intent.searchSubCategory || null,
                  brand: intent.searchBrand || null,
                  material: intent.searchMaterial || null,
                  colour: intent.searchColour || null,
                  size: intent.searchSize || null,
                  min_price: minP,
                  max_price: maxP,
                  sort_by: 'relevance',
                  limit: 18,
                  offset: 0,
                },
                abortCtrl.signal,
              )
              if ((altRes.total || 0) > 0) {
                resolvedQuery = singular
                searchRes = altRes
              }
            }
          }

          if (abortCtrl.signal.aborted) return

          const matchedPids = searchRes.items
            .map((p) => p.product_id)
            .filter((id): id is string => Boolean(id && id.trim()))
          crossPageContextRef.current = {
            productIds: matchedPids.slice(0, 12),
            query: resolvedQuery || stageLabel,
          }

          setDiscoveryResults(searchRes.items)
          triggerDiscoveryCommand({
            query: resolvedQuery,
            category: intent.searchCategory,
            subCategory: intent.searchSubCategory,
            brand: intent.searchBrand,
            material: intent.searchMaterial,
            colour: intent.searchColour,
            size: intent.searchSize,
            minPrice: intent.searchMinPrice,
            maxPrice: intent.searchMaxPrice,
            reset: true,
            preloadedResponse: searchRes,
          })
          setView('discover')

          const filterNotes = [
            intent.searchMaterial ? `material ${intent.searchMaterial}` : '',
            intent.searchColour ? `colour ${intent.searchColour}` : '',
            intent.searchSize ? `size ${intent.searchSize}` : '',
            intent.searchMaxPrice ? `under ₹${Number(intent.searchMaxPrice).toLocaleString('en-IN')}` : '',
            intent.searchMinPrice ? `above ₹${Number(intent.searchMinPrice).toLocaleString('en-IN')}` : '',
          ].filter(Boolean)
          const filterSuffix = filterNotes.length > 0 ? ` (${filterNotes.join(', ')})` : ''
          const targetDesc = resolvedQuery ? `"${resolvedQuery}"${filterSuffix}` : filterNotes.join(', ') || 'all products'

          const verifiedMsg =
            searchRes.total > 0
              ? `Opened Product Discovery and loaded ${searchRes.total} verified result(s) for ${targetDesc}.`
              : `Opened Product Discovery for ${targetDesc}. No matching products exist in our verified catalogue.`

          appendLocalTurn(trimmed, verifiedMsg)
          setNavVoiceFeedback(verifiedMsg)
        } catch (err) {
          if (err instanceof DOMException && err.name === 'AbortError') return
          const errMsg = err instanceof Error ? err.message : 'Failed to execute catalogue search.'
          appendLocalTurn(trimmed, `Could not complete search in Product Discovery: ${errMsg}`)
          setNavVoiceFeedback(errMsg)
        } finally {
          if (!abortCtrl.signal.aborted) setChatLoading(false)
        }
        return
      }

      // 3. PRODUCT_COMPARISON -> sequential catalogue search, ID resolution, compare API verification, navigation & render
      if (intent.category === 'PRODUCT_COMPARISON' && intent.comparisonPlan) {
        const plan = intent.comparisonPlan
        if (plan.kind === 'clear') {
          clearCompare()
          appendLocalTurn(trimmed, 'Cleared all items from Compare Products.')
          setNavVoiceFeedback('Cleared Compare Products.')
          return
        }
        if (plan.kind === 'add_current') {
          const pool = getContextProducts()
          const target = st.inspectedProduct || pool[0]
          if (!target) {
            const msg = 'Search or open a product first so I know which product to add to comparison.'
            appendLocalTurn(trimmed, msg)
            setNavVoiceFeedback(msg)
            return
          }
          addToCompare(target)
          const msg = `Added ${target.title} (${target.product_id}) to Compare Products.`
          appendLocalTurn(trimmed, msg)
          setNavVoiceFeedback(msg)
          return
        }
        if (plan.kind === 'add_ordinal') {
          const pool = getContextProducts()
          const target = pool[plan.index === -1 ? pool.length - 1 : plan.index]
          if (!target) {
            const msg = 'Could not find that product in the current results.'
            appendLocalTurn(trimmed, msg)
            setNavVoiceFeedback(msg)
            return
          }
          addToCompare(target)
          const msg = `Added ${target.title} (${target.product_id}) to Compare Products.`
          appendLocalTurn(trimmed, msg)
          setNavVoiceFeedback(msg)
          return
        }
        if (plan.kind === 'remove_ordinal') {
          const target = st.compareList[plan.index === -1 ? st.compareList.length - 1 : plan.index]
          if (!target?.product_id) {
            const msg = 'Could not find that item in Compare Products.'
            appendLocalTurn(trimmed, msg)
            setNavVoiceFeedback(msg)
            return
          }
          removeFromCompare(target.product_id)
          const msg = `Removed ${target.title} (${target.product_id}) from Compare Products.`
          appendLocalTurn(trimmed, msg)
          setNavVoiceFeedback(msg)
          return
        }
        if (plan.kind === 'followup_question') {
          const direct = answerComparisonFollowUp(plan.question, st.compareList)
          if (direct) {
            appendLocalTurn(trimmed, direct)
            setNavVoiceFeedback(direct)
            return
          }
          const ids = st.compareList
            .map((p) => p.product_id)
            .filter((id): id is string => Boolean(id && id.trim()))
          await sendBackendChat(ids.length >= 2 ? `Compare ${ids.join(' vs ')} — ${plan.question}` : plan.question, opts)
          return
        }

        voiceActionAbortRef.current?.abort()
        const cmpAbortCtrl = new AbortController()
        voiceActionAbortRef.current = cmpAbortCtrl

        const myCmpSeq = ++compareRequestSeqRef.current
        // Immediately discard old comparison results before resolving the new comparison
        setCompareSession((prev) => applyClearCompare(prev))
        setChatLoading(true)
        setChatError(null)
        executionStageCbRef.current?.('Comparing products...')
        setNavVoiceFeedback('Comparing products...')

        try {
          const outcome = await executeDynamicComparisonPlan(plan, {
            contextProducts: getContextProducts(),
            compareList: st.compareList,
            inspectedProduct: st.inspectedProduct,
            signal: cmpAbortCtrl.signal,
          })

          // Latest-comparison-wins guard against slower overlapping async requests
          if (myCmpSeq !== compareRequestSeqRef.current || cmpAbortCtrl.signal.aborted) return

          if (outcome.status === 'ready') {
            const ids = outcome.selected
              .map((p) => p.product_id)
              .filter((id): id is string => Boolean(id && id.trim()))

            if (ids.length < 2) {
              const msg = 'Could not verify two distinct product IDs for comparison.'
              appendLocalTurn(trimmed, msg)
              setNavVoiceFeedback(msg)
              return
            }

            const verifiedCompare = await api.compareProducts(ids, null, null, cmpAbortCtrl.signal)
            if (myCmpSeq !== compareRequestSeqRef.current || cmpAbortCtrl.signal.aborted) return

            if (!verifiedCompare || verifiedCompare.products.length < 2) {
              const msg = 'Comparison API did not return both products.'
              appendLocalTurn(trimmed, msg)
              setNavVoiceFeedback(msg)
              return
            }

            setCompareSession((prev) => applyReplaceComparison(prev, outcome.selected, verifiedCompare))
            crossPageContextRef.current = {
              productIds: ids,
              query: outcome.selected.map((p) => p.title).join(' vs '),
            }
            setInspectedProduct(null)
            setView('compare')

            appendLocalTurn(trimmed, outcome.confirmationMessage)
            setNavVoiceFeedback(
              `Opened Compare Products (${outcome.selected[0].product_id} vs ${outcome.selected[1].product_id}).`,
            )
            return
          }

          if (outcome.status === 'clarify' && outcome.candidates.length > 0) {
            const candidateIds = outcome.candidates
              .map((p) => p.product_id)
              .filter((id): id is string => Boolean(id && id.trim()))
            const clarifyResp: ChatResponse = {
              conversation_id: st.conversationId || 'local-clarify',
              turn_number: st.messages.length,
              action: 'clarify',
              question_kind: 'product',
              answer_text: outcome.message,
              cited_product_ids: candidateIds,
              cited_policy_sections: [],
              stated_prices: [],
              stated_facts: [],
              products: outcome.candidates,
              clarification_options: [],
              evidence: {
                trust_label: 'Needs Clarification',
                verification_status: 'clarify',
                matched_count: outcome.candidates.length,
                parsed_constraints: {},
                cited_products: outcome.candidates,
                policy_records: [],
                stated_facts: [],
                stated_prices: [],
                notes: [],
              },
              state: (st.convState || {
                conversation_id: st.conversationId || 'local-clarify',
                required_attributes: {},
                optional_preferences: {},
                clarification_state: {},
                active_product_ids: candidateIds,
              }) as ConversationState,
              latency_ms: 0,
              tokens_in: 0,
              tokens_out: 0,
            }
            appendLocalTurn(trimmed, outcome.message, clarifyResp)
            setNavVoiceFeedback(outcome.message.split('\n')[0])
            return
          }

          appendLocalTurn(trimmed, outcome.message)
          setNavVoiceFeedback(outcome.message.split('\n')[0])
        } catch (err) {
          if (err instanceof DOMException && err.name === 'AbortError') return
          const msg = err instanceof Error ? err.message : 'Comparison execution failed.'
          appendLocalTurn(trimmed, `Unable to complete comparison: ${msg}`)
          setNavVoiceFeedback(msg)
        } finally {
          if (!cmpAbortCtrl.signal.aborted) setChatLoading(false)
        }
        return
      }

      // 4. PRODUCT_INFORMATION, POLICY_QUESTION, and GENERAL_QUESTION stay in AI Assistant chat
      executionStageCbRef.current?.(
        intent.category === 'POLICY_QUESTION'
          ? 'Retrieving policy information...'
          : 'Retrieving verified catalogue details...',
      )
      await sendBackendChat(trimmed, opts)
    },
    [
      addToCompare,
      appendLocalTurn,
      clearCompare,
      removeFromCompare,
      sendBackendChat,
      setAiNavigationOff,
      setCompareProducts,
      triggerDiscoveryCommand,
    ],
  )

  const submitChatQueryRef = useRef(submitChatQuery)
  submitChatQueryRef.current = submitChatQuery

  const getOrCreateController = useCallback((): NavVoiceController => {
    if (!navControllerRef.current) {
      navControllerRef.current = new NavVoiceController({
        onCommand: async (transcript, setExecutionStage) => {
          executionStageCbRef.current = setExecutionStage
          setExecutionStage('Executing command...')
          try {
            await submitChatQueryRef.current(transcript)
          } finally {
            executionStageCbRef.current = null
          }
        },
        onSnapshotChange: (snap) => {
          setNavVoiceSnap(snap)
        },
      })
    }
    return navControllerRef.current
  }, [])

  // Side-effect-free toggle outside React state updaters (StrictMode & concurrent safe)
  const toggleAiNavigation = useCallback(() => {
    const controller = getOrCreateController()
    if (!navWantedRef.current) {
      navWantedRef.current = true
      window.dispatchEvent(new CustomEvent('nocap:stop-mic-source', { detail: { source: 'ai-navigation' } }))
      setAiNavigationEnabled(true)
      setNavVoiceFeedback(null)
      void controller.start()
    } else {
      navWantedRef.current = false
      setAiNavigationEnabled(false)
      setNavVoiceFeedback(null)
      controller.stop()
    }
  }, [getOrCreateController])

  const retryAiNavigationVoice = useCallback(() => {
    const controller = getOrCreateController()
    navWantedRef.current = true
    window.dispatchEvent(new CustomEvent('nocap:stop-mic-source', { detail: { source: 'ai-navigation' } }))
    setAiNavigationEnabled(true)
    setNavVoiceFeedback(null)
    void controller.retry()
  }, [getOrCreateController])

  const toggleNavVoiceLang = useCallback(() => {
    const controller = getOrCreateController()
    const current = controller.getSnapshot().lang
    controller.setLanguage(current === 'en-IN' ? 'hi-IN' : 'en-IN')
  }, [getOrCreateController])

  useEffect(() => {
    const stopListener = (ev: Event) => {
      const detail = (ev as CustomEvent<{ source?: string }>).detail
      if (detail?.source === 'original-mic' && navWantedRef.current) {
        navWantedRef.current = false
        setAiNavigationEnabled(false)
        navControllerRef.current?.stop()
      }
    }
    window.addEventListener('nocap:stop-mic-source', stopListener)
    return () => {
      window.removeEventListener('nocap:stop-mic-source', stopListener)
      navWantedRef.current = false
      navControllerRef.current?.dispose()
      navControllerRef.current = null
    }
  }, [])

  const askAboutProduct = useCallback(
    (p: Product) => {
      const pid = p.product_id?.trim()
      if (!pid) return
      setInspectedProduct(null)
      submitChatQuery(`Tell me verified price, stock and specs for ${p.title} (${pid})`, {
        selectedProductId: pid,
        resetContext: true,
      })
    },
    [submitChatQuery],
  )

  return (
    <AppContext.Provider
      value={{
        view,
        setView,
        health,
        refreshHealth,
        conversationId,
        messages,
        convState,
        chatLoading,
        chatError,
        conversations,
        aiNavigationEnabled,
        navVoiceState: navVoiceSnap.state,
        navVoiceStatusText: navVoiceSnap.statusText,
        navVoiceActive: navVoiceSnap.state === 'LISTENING',
        navVoiceLang: navVoiceSnap.lang,
        navVoiceTranscript: navVoiceSnap.transcript,
        navVoiceFeedback,
        navVoiceError: navVoiceSnap.error,
        toggleAiNavigation,
        retryAiNavigationVoice,
        setAiNavigationOff,
        toggleNavVoiceLang,
        refreshConversations,
        startNewChat,
        loadConversation,
        submitChatQuery,
        inspectedProduct,
        setInspectedProduct: setInspectedProductWithContext,
        discoveryResults,
        setDiscoveryResults: setDiscoveryResultsWithContext,
        discoveryCommand,
        triggerDiscoveryCommand,
        compareSessionId: compareSession.sessionId,
        compareList: compareSession.items,
        preloadedCompareResult: compareSession.preloadedResult,
        setCompareProducts,
        addToCompare,
        removeFromCompare,
        clearCompare,
        askAboutProduct,
      }}
    >
      {children}
    </AppContext.Provider>
  )
}

export function useApp(): AppContextValue {
  const ctx = useContext(AppContext)
  if (!ctx) throw new Error('useApp must be used inside AppProvider')
  return ctx
}
