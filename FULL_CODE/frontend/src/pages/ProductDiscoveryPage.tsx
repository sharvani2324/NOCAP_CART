import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Filter, Loader2, RotateCcw, Search } from 'lucide-react'
import { api } from '../services/api'
import { useApp } from '../context/AppContext'
import { VoiceInputButton } from '../components/VoiceInputButton'
import { ProductCard } from '../products/ProductCard'
import type { CatalogueFacets, FacetOption, Product, ProductSearchResponse } from '../types'

const EMPTY_FACETS: CatalogueFacets = {
  total_products: 0,
  categories: [],
  sub_categories: [],
  brands: [],
  colours: [],
  materials: [],
  sizes: [],
  category_options: [],
  sub_category_options: [],
  brand_options: [],
  material_options: [],
  colour_options: [],
  size_options: [],
  price_min: 0,
  price_max: 0,
  global_price_min: 0,
  global_price_max: 0,
}

function buildSelectOptions(
  options: FacetOption[] | undefined,
  fallbackValues: string[] | undefined,
  selectedValue: string,
): FacetOption[] {
  const list: FacetOption[] =
    options && options.length > 0
      ? [...options]
      : (fallbackValues || []).map((value) => ({ value, count: 0 }))

  if (
    selectedValue &&
    !list.some((opt) => opt.value.toLowerCase() === selectedValue.toLowerCase())
  ) {
    list.unshift({ value: selectedValue, count: 0 })
  }
  return list
}

interface SavedDiscoveryFilters {
  query: string
  category: string
  subCategory: string
  brand: string
  material: string
  colour: string
  size: string
  minPrice: string
  maxPrice: string
  inStockOnly: boolean
  sortBy: string
  page: number
}

function loadSavedFilters(): SavedDiscoveryFilters {
  try {
    const raw = typeof window !== 'undefined' ? window.sessionStorage.getItem('nocap:discovery_filters') : null
    if (raw) {
      const parsed = JSON.parse(raw) as Partial<SavedDiscoveryFilters>
      return {
        query: typeof parsed.query === 'string' ? parsed.query : '',
        category: typeof parsed.category === 'string' ? parsed.category : '',
        subCategory: typeof parsed.subCategory === 'string' ? parsed.subCategory : '',
        brand: typeof parsed.brand === 'string' ? parsed.brand : '',
        material: typeof parsed.material === 'string' ? parsed.material : '',
        colour: typeof parsed.colour === 'string' ? parsed.colour : '',
        size: typeof parsed.size === 'string' ? parsed.size : '',
        minPrice: typeof parsed.minPrice === 'string' ? parsed.minPrice : '',
        maxPrice: typeof parsed.maxPrice === 'string' ? parsed.maxPrice : '',
        inStockOnly: Boolean(parsed.inStockOnly),
        sortBy: typeof parsed.sortBy === 'string' ? parsed.sortBy : 'relevance',
        page: typeof parsed.page === 'number' && parsed.page >= 0 ? parsed.page : 0,
      }
    }
  } catch {
    // ignore storage parse failure
  }
  return {
    query: '',
    category: '',
    subCategory: '',
    brand: '',
    material: '',
    colour: '',
    size: '',
    minPrice: '',
    maxPrice: '',
    inStockOnly: false,
    sortBy: 'relevance',
    page: 0,
  }
}

export const ProductDiscoveryPage: React.FC = () => {
  const { setDiscoveryResults, discoveryCommand } = useApp()
  const [savedInitial] = useState<SavedDiscoveryFilters>(() => loadSavedFilters())
  const hasVoiceCmdOnMount = Boolean(discoveryCommand)
  const [facets, setFacets] = useState<CatalogueFacets>(() => ({
    ...EMPTY_FACETS,
    ...(discoveryCommand?.preloadedResponse?.facets || {}),
  }))

  const [query, setQuery] = useState(() => (hasVoiceCmdOnMount ? (discoveryCommand?.query ?? '') : savedInitial.query))
  const [category, setCategory] = useState(() => (hasVoiceCmdOnMount ? (discoveryCommand?.category ?? '') : savedInitial.category))
  const [subCategory, setSubCategory] = useState(() => (hasVoiceCmdOnMount ? (discoveryCommand?.subCategory ?? '') : savedInitial.subCategory))
  const [brand, setBrand] = useState(() => (hasVoiceCmdOnMount ? (discoveryCommand?.brand ?? '') : savedInitial.brand))
  const [material, setMaterial] = useState(() => (hasVoiceCmdOnMount ? (discoveryCommand?.material ?? '') : savedInitial.material))
  const [colour, setColour] = useState(() => (hasVoiceCmdOnMount ? (discoveryCommand?.colour ?? '') : savedInitial.colour))
  const [size, setSize] = useState(() => (hasVoiceCmdOnMount ? (discoveryCommand?.size ?? '') : savedInitial.size))
  const [minPrice, setMinPrice] = useState(() => (hasVoiceCmdOnMount ? (discoveryCommand?.minPrice ?? '') : savedInitial.minPrice))
  const [maxPrice, setMaxPrice] = useState(() => (hasVoiceCmdOnMount ? (discoveryCommand?.maxPrice ?? '') : savedInitial.maxPrice))
  const [inStockOnly, setInStockOnly] = useState(() => (hasVoiceCmdOnMount ? false : savedInitial.inStockOnly))
  const [sortBy, setSortBy] = useState<string>(() => (hasVoiceCmdOnMount ? (discoveryCommand?.sortBy ?? 'relevance') : savedInitial.sortBy))
  const [page, setPage] = useState(() => (hasVoiceCmdOnMount ? 0 : savedInitial.page))

  const [items, setItems] = useState<Product[]>(() => discoveryCommand?.preloadedResponse?.items ?? [])
  const [total, setTotal] = useState(() => discoveryCommand?.preloadedResponse?.total ?? 0)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [voiceListening, setVoiceListening] = useState(false)

  const PAGE_SIZE = 18
  const abortRef = useRef<AbortController | null>(null)
  const debounceTimerRef = useRef<number | null>(null)
  const inFlightKeyRef = useRef<string>('')
  const responseCacheRef = useRef<Map<string, ProductSearchResponse>>(new Map())
  const lastFetchedKeyRef = useRef<string>(
    discoveryCommand?.preloadedResponse
      ? JSON.stringify({
          query: (discoveryCommand.query ?? '').trim(),
          category: discoveryCommand.category || null,
          sub_category: discoveryCommand.subCategory || null,
          brand: discoveryCommand.brand || null,
          material: discoveryCommand.material || null,
          colour: discoveryCommand.colour || null,
          size: discoveryCommand.size || null,
          min_price: discoveryCommand.minPrice ? Math.floor(Number(discoveryCommand.minPrice)) : null,
          max_price: discoveryCommand.maxPrice ? Math.floor(Number(discoveryCommand.maxPrice)) : null,
          in_stock_only: false,
          sort_by: discoveryCommand.sortBy ?? 'relevance',
          limit: PAGE_SIZE,
          offset: 0,
        })
      : '',
  )
  const initialPageRef = useRef<number>(hasVoiceCmdOnMount ? 0 : savedInitial.page)
  const prevTextKeyRef = useRef<string>(`${query}|${minPrice}|${maxPrice}`)
  const hasMountedRef = useRef(false)
  const skipPreloadedSearchRef = useRef(Boolean(discoveryCommand?.preloadedResponse))
  const handledNonceRef = useRef<number | null>(discoveryCommand?.nonce ?? null)

  const parsedMinPrice = minPrice.trim() !== '' ? Number(minPrice) : null
  const parsedMaxPrice = maxPrice.trim() !== '' ? Number(maxPrice) : null
  const negativePriceInvalid =
    (parsedMinPrice !== null && (Number.isNaN(parsedMinPrice) || parsedMinPrice < 0)) ||
    (parsedMaxPrice !== null && (Number.isNaN(parsedMaxPrice) || parsedMaxPrice < 0))
  const priceRangeInvalid =
    parsedMinPrice !== null &&
    parsedMaxPrice !== null &&
    !Number.isNaN(parsedMinPrice) &&
    !Number.isNaN(parsedMaxPrice) &&
    parsedMinPrice > parsedMaxPrice

  const runSearch = useCallback(
    async (pageIdx = 0, force = false) => {
      if (debounceTimerRef.current !== null) {
        window.clearTimeout(debounceTimerRef.current)
        debounceTimerRef.current = null
      }
      if (negativePriceInvalid) {
        setItems([])
        setTotal(0)
        setError('Price filters must be zero or positive numbers.')
        return
      }
      if (priceRangeInvalid) {
        setItems([])
        setTotal(0)
        setError('Minimum price cannot be greater than maximum price.')
        return
      }

      const payload = {
        query: query.trim(),
        category: category || null,
        sub_category: subCategory || null,
        brand: brand || null,
        material: material || null,
        colour: colour || null,
        size: size || null,
        min_price:
          parsedMinPrice !== null && !Number.isNaN(parsedMinPrice) && parsedMinPrice >= 0
            ? Math.floor(parsedMinPrice)
            : null,
        max_price:
          parsedMaxPrice !== null && !Number.isNaN(parsedMaxPrice) && parsedMaxPrice >= 0
            ? Math.floor(parsedMaxPrice)
            : null,
        in_stock_only: inStockOnly,
        sort_by: sortBy,
        limit: PAGE_SIZE,
        offset: pageIdx * PAGE_SIZE,
      }
      const reqKey = JSON.stringify(payload)
      if (!force && (reqKey === lastFetchedKeyRef.current || reqKey === inFlightKeyRef.current)) {
        return
      }
      if (force && reqKey === inFlightKeyRef.current) {
        return
      }

      if (!force) {
        const cached = responseCacheRef.current.get(reqKey)
        if (cached) {
          lastFetchedKeyRef.current = reqKey
          setItems(cached.items)
          setTotal(cached.total)
          setPage(pageIdx)
          if (cached.facets && Object.keys(cached.facets).length > 0) {
            setFacets((prev) => ({ ...prev, ...cached.facets }))
          }
          return
        }
      }

      abortRef.current?.abort()
      const controller = new AbortController()
      abortRef.current = controller
      inFlightKeyRef.current = reqKey

      setLoading(true)
      setError(null)
      try {
        const res = await api.searchProducts(payload, controller.signal)
        if (responseCacheRef.current.size >= 40) {
          const oldestKey = responseCacheRef.current.keys().next().value
          if (oldestKey !== undefined) responseCacheRef.current.delete(oldestKey)
        }
        responseCacheRef.current.set(reqKey, res)
        lastFetchedKeyRef.current = reqKey
        setItems(res.items)
        setTotal(res.total)
        setPage(pageIdx)
        if (res.facets && Object.keys(res.facets).length > 0) {
          setFacets((prev) => ({ ...prev, ...res.facets }))
        }
      } catch (err) {
        if (inFlightKeyRef.current === reqKey) {
          inFlightKeyRef.current = ''
        }
        if (err instanceof DOMException && err.name === 'AbortError') {
          if (abortRef.current === controller) {
            setLoading(false)
          }
          return
        }
        lastFetchedKeyRef.current = ''
        setError(err instanceof Error ? err.message : 'Failed to search catalogue')
      } finally {
        if (inFlightKeyRef.current === reqKey) {
          inFlightKeyRef.current = ''
        }
        if (abortRef.current === controller) {
          setLoading(false)
        }
      }
    },
    [
      query,
      category,
      subCategory,
      brand,
      material,
      colour,
      size,
      parsedMinPrice,
      parsedMaxPrice,
      negativePriceInvalid,
      priceRangeInvalid,
      inStockOnly,
      sortBy,
    ],
  )

  useEffect(() => {
    const currentTextKey = `${query}|${minPrice}|${maxPrice}`
    const textChanged = currentTextKey !== prevTextKeyRef.current
    prevTextKeyRef.current = currentTextKey

    if (skipPreloadedSearchRef.current) {
      skipPreloadedSearchRef.current = false
      hasMountedRef.current = true
      return
    }

    if (!hasMountedRef.current || !textChanged) {
      const startPage = !hasMountedRef.current ? initialPageRef.current : 0
      hasMountedRef.current = true
      initialPageRef.current = 0
      void runSearch(startPage)
      return
    }

    debounceTimerRef.current = window.setTimeout(() => {
      void runSearch(0)
    }, 120)
    return () => {
      if (debounceTimerRef.current !== null) {
        window.clearTimeout(debounceTimerRef.current)
        debounceTimerRef.current = null
      }
    }
  }, [runSearch, query, minPrice, maxPrice])

  useEffect(() => {
    return () => {
      abortRef.current?.abort()
      abortRef.current = null
      inFlightKeyRef.current = ''
    }
  }, [])

  const resetFilters = useCallback(() => {
    setQuery('')
    setCategory('')
    setSubCategory('')
    setBrand('')
    setMaterial('')
    setColour('')
    setSize('')
    setMinPrice('')
    setMaxPrice('')
    setInStockOnly(false)
    setSortBy('relevance')
  }, [])

  useEffect(() => {
    setDiscoveryResults(items)
  }, [items, setDiscoveryResults])

  useEffect(() => {
    try {
      window.sessionStorage.setItem(
        'nocap:discovery_filters',
        JSON.stringify({
          query,
          category,
          subCategory,
          brand,
          material,
          colour,
          size,
          minPrice,
          maxPrice,
          inStockOnly,
          sortBy,
          page,
        }),
      )
    } catch {
      // ignore storage quota errors
    }
  }, [query, category, subCategory, brand, material, colour, size, minPrice, maxPrice, inStockOnly, sortBy, page])

  useEffect(() => {
    if (facets.total_products > 0) return
    let active = true
    api.getFacets()
      .then((res) => {
        if (active && res && res.total_products > 0) {
          setFacets((prev) => ({ ...prev, ...res }))
        }
      })
      .catch(() => {
        // runSearch handles user-facing error banner
      })
    return () => {
      active = false
    }
  }, [facets.total_products])

  useEffect(() => {
    if (!discoveryCommand || discoveryCommand.nonce === handledNonceRef.current) return
    handledNonceRef.current = discoveryCommand.nonce
    const nextQuery = typeof discoveryCommand.query === 'string' ? discoveryCommand.query : ''
    const nextCat = discoveryCommand.category ?? ''
    const nextSub = discoveryCommand.subCategory ?? ''
    const nextBrand = discoveryCommand.brand ?? ''
    const nextMat = discoveryCommand.material ?? ''
    const nextCol = discoveryCommand.colour ?? ''
    const nextSize = discoveryCommand.size ?? ''
    const nextMin = typeof discoveryCommand.minPrice === 'string' ? discoveryCommand.minPrice : ''
    const nextMax = typeof discoveryCommand.maxPrice === 'string' ? discoveryCommand.maxPrice : ''
    const nextSort = discoveryCommand.sortBy || 'relevance'

    if (discoveryCommand.reset) {
      resetFilters()
    }
    if (typeof discoveryCommand.query === 'string') setQuery(nextQuery)
    if (discoveryCommand.category !== undefined) setCategory(nextCat)
    if (discoveryCommand.subCategory !== undefined) setSubCategory(nextSub)
    if (discoveryCommand.brand !== undefined) setBrand(nextBrand)
    if (discoveryCommand.material !== undefined) setMaterial(nextMat)
    if (discoveryCommand.colour !== undefined) setColour(nextCol)
    if (discoveryCommand.size !== undefined) setSize(nextSize)
    if (typeof discoveryCommand.minPrice === 'string') setMinPrice(nextMin)
    if (typeof discoveryCommand.maxPrice === 'string') setMaxPrice(nextMax)
    if (discoveryCommand.sortBy) setSortBy(nextSort)

    if (discoveryCommand.preloadedResponse) {
      skipPreloadedSearchRef.current = true
      prevTextKeyRef.current = `${nextQuery}|${nextMin}|${nextMax}`
      lastFetchedKeyRef.current = JSON.stringify({
        query: nextQuery.trim(),
        category: nextCat || null,
        sub_category: nextSub || null,
        brand: nextBrand || null,
        material: nextMat || null,
        colour: nextCol || null,
        size: nextSize || null,
        min_price: nextMin ? Math.floor(Number(nextMin)) : null,
        max_price: nextMax ? Math.floor(Number(nextMax)) : null,
        in_stock_only: false,
        sort_by: nextSort,
        limit: PAGE_SIZE,
        offset: 0,
      })
      setItems(discoveryCommand.preloadedResponse.items)
      setTotal(discoveryCommand.preloadedResponse.total)
      setPage(0)
      if (discoveryCommand.preloadedResponse.facets) {
        setFacets((prev) => ({ ...prev, ...discoveryCommand.preloadedResponse?.facets }))
      }
    }
  }, [discoveryCommand, resetFilters])

  const categoryOptions = useMemo(
    () => buildSelectOptions(facets.category_options, facets.categories, category),
    [facets.category_options, facets.categories, category],
  )
  const subCategoryOptions = useMemo(
    () => buildSelectOptions(facets.sub_category_options, facets.sub_categories, subCategory),
    [facets.sub_category_options, facets.sub_categories, subCategory],
  )
  const brandOptions = useMemo(
    () => buildSelectOptions(facets.brand_options, facets.brands, brand),
    [facets.brand_options, facets.brands, brand],
  )
  const materialOptions = useMemo(
    () => buildSelectOptions(facets.material_options, facets.materials, material),
    [facets.material_options, facets.materials, material],
  )
  const colourOptions = useMemo(
    () => buildSelectOptions(facets.colour_options, facets.colours, colour),
    [facets.colour_options, facets.colours, colour],
  )
  const sizeOptions = useMemo(
    () => buildSelectOptions(facets.size_options, facets.sizes, size),
    [facets.size_options, facets.sizes, size],
  )

  const totalCatalogCount = facets.total_products || 5000
  const hasPriceBounds = facets.price_max > 0
  const minPlaceholder = hasPriceBounds
    ? `Min ₹ (${facets.price_min.toLocaleString('en-IN')}+)`
    : 'Min ₹'
  const maxPlaceholder = hasPriceBounds
    ? `Max ₹ (≤${facets.price_max.toLocaleString('en-IN')})`
    : 'Max ₹'

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-[#F3EFE7]">Product Discovery Engine</h1>
          <p className="text-sm text-[#A9A39A]">
            Structured search &amp; filtering across the verified {totalCatalogCount.toLocaleString('en-IN')}-product catalogue
          </p>
        </div>
        <div className="font-mono text-xs px-3 py-1.5 rounded-full bg-[#252525] border border-[#C8B99A]/25 text-[#C8B99A]">
          {total.toLocaleString()} verified match{total === 1 ? '' : 'es'}
        </div>
      </div>

      {/* Filter Bar */}
      <div className="rounded-2xl bg-[#252525] border border-[#C8B99A]/15 p-4 space-y-3 shadow-md shadow-black/30">
        <form
          onSubmit={(e) => {
            e.preventDefault()
            void runSearch(0, true)
          }}
          className="flex flex-wrap gap-2 items-center"
        >
          <div className="flex-1 min-w-[220px] relative">
            <Search className="w-4 h-4 text-[#C8B99A] absolute left-3 top-3" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search title, SKU, brand, specs..."
              className="w-full pl-9 pr-3 py-2 rounded-xl bg-[#151515] border border-[#C8B99A]/20 text-sm text-[#F3EFE7] placeholder-[#A9A39A] focus:border-[#C8B99A] focus:outline-none"
            />
          </div>
          <VoiceInputButton
            ariaLabel="Voice search products"
            onListeningChange={setVoiceListening}
            onTranscript={(transcript) => setQuery(transcript)}
          />
          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value)}
            className="px-3 py-2 rounded-xl bg-[#151515] border border-[#C8B99A]/20 text-xs font-semibold text-[#F3EFE7] focus:border-[#C8B99A] focus:outline-none"
          >
            <option value="relevance">Sort: Relevance</option>
            <option value="price_asc">Price: Low to High</option>
            <option value="price_desc">Price: High to Low</option>
            <option value="rating_desc">Rating: Highest</option>
          </select>
          <button
            type="button"
            onClick={resetFilters}
            className="px-3 py-2 rounded-xl bg-[#151515] border border-[#C8B99A]/25 text-xs font-semibold text-[#C8B99A] hover:border-[#C8B99A] hover:text-[#F3EFE7] inline-flex items-center gap-1 transition-colors"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            Reset
          </button>
        </form>

        {voiceListening && (
          <div className="text-xs text-[#C8B99A] font-medium flex items-center gap-2 px-1">
            <span className="w-2 h-2 rounded-full bg-[#C8B99A] animate-pulse" />
            Listening... Speak your product search query (click the microphone icon again to stop).
          </div>
        )}

        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2.5 pt-1">
          <select
            aria-label="Category filter"
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="px-2.5 py-2 rounded-xl bg-[#151515] border border-[#C8B99A]/20 text-xs text-[#F3EFE7] focus:border-[#C8B99A] focus:outline-none"
          >
            <option value="">All Categories</option>
            {categoryOptions.map((c) => (
              <option key={c.value} value={c.value}>
                {c.value} ({c.count})
              </option>
            ))}
          </select>

          <select
            aria-label="Sub-category filter"
            value={subCategory}
            onChange={(e) => setSubCategory(e.target.value)}
            className="px-2.5 py-2 rounded-xl bg-[#151515] border border-[#C8B99A]/20 text-xs text-[#F3EFE7] focus:border-[#C8B99A] focus:outline-none"
          >
            <option value="">All Sub-Categories</option>
            {subCategoryOptions.map((sc) => (
              <option key={sc.value} value={sc.value}>
                {sc.value} ({sc.count})
              </option>
            ))}
          </select>

          <select
            aria-label="Brand filter"
            value={brand}
            onChange={(e) => setBrand(e.target.value)}
            className="px-2.5 py-2 rounded-xl bg-[#151515] border border-[#C8B99A]/20 text-xs text-[#F3EFE7] focus:border-[#C8B99A] focus:outline-none"
          >
            <option value="">All Brands ({brandOptions.length})</option>
            {brandOptions.map((b) => (
              <option key={b.value} value={b.value}>
                {b.value} ({b.count})
              </option>
            ))}
          </select>

          <select
            aria-label="Material filter"
            value={material}
            onChange={(e) => setMaterial(e.target.value)}
            className="px-2.5 py-2 rounded-xl bg-[#151515] border border-[#C8B99A]/20 text-xs text-[#F3EFE7] focus:border-[#C8B99A] focus:outline-none"
          >
            <option value="">All Materials</option>
            {materialOptions.map((m) => (
              <option key={m.value} value={m.value}>
                {m.value}
              </option>
            ))}
          </select>

          <select
            aria-label="Colour filter"
            value={colour}
            onChange={(e) => setColour(e.target.value)}
            className="px-2.5 py-2 rounded-xl bg-[#151515] border border-[#C8B99A]/20 text-xs text-[#F3EFE7] focus:border-[#C8B99A] focus:outline-none"
          >
            <option value="">All Colours</option>
            {colourOptions.map((c) => (
              <option key={c.value} value={c.value}>
                {c.value}
              </option>
            ))}
          </select>

          <select
            aria-label="Size filter"
            value={size}
            onChange={(e) => setSize(e.target.value)}
            className="px-2.5 py-2 rounded-xl bg-[#151515] border border-[#C8B99A]/20 text-xs text-[#F3EFE7] focus:border-[#C8B99A] focus:outline-none"
          >
            <option value="">All Sizes</option>
            {sizeOptions.map((s) => (
              <option key={s.value} value={s.value}>
                {s.value}
              </option>
            ))}
          </select>

          <input
            aria-label="Minimum price"
            type="number"
            min={0}
            value={minPrice}
            onChange={(e) => setMinPrice(e.target.value)}
            placeholder={minPlaceholder}
            className="px-2.5 py-2 rounded-xl bg-[#151515] border border-[#C8B99A]/20 text-xs text-[#F3EFE7] placeholder-[#A9A39A] focus:border-[#C8B99A] focus:outline-none"
          />

          <input
            aria-label="Maximum price"
            type="number"
            min={0}
            value={maxPrice}
            onChange={(e) => setMaxPrice(e.target.value)}
            placeholder={maxPlaceholder}
            className="px-2.5 py-2 rounded-xl bg-[#151515] border border-[#C8B99A]/20 text-xs text-[#F3EFE7] placeholder-[#A9A39A] focus:border-[#C8B99A] focus:outline-none"
          />
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2">
          <label className="inline-flex items-center gap-2 text-xs font-medium text-[#C8B99A] cursor-pointer">
            <input
              type="checkbox"
              checked={inStockOnly}
              onChange={(e) => setInStockOnly(e.target.checked)}
              className="accent-[#C8B99A] rounded"
            />
            <Filter className="w-3.5 h-3.5 text-[#C8B99A]" />
            Only show in-stock / low-stock products
          </label>

          {hasPriceBounds && (
            <div className="text-[11px] font-mono text-[#A9A39A]">
              Available price range: ₹{facets.price_min.toLocaleString('en-IN')} – ₹{facets.price_max.toLocaleString('en-IN')}
            </div>
          )}
        </div>
      </div>

      {error && (
        <div className="p-4 rounded-xl bg-[#252525] border border-[#C8B99A]/60 text-sm text-[#F3EFE7] flex flex-wrap items-center justify-between gap-3">
          <span>{error}</span>
          <button
            type="button"
            onClick={() => void runSearch(page, true)}
            className="px-3 py-1.5 rounded-lg bg-[#C8B99A] text-[#151515] font-semibold text-xs hover:bg-[#F3EFE7] transition-colors"
          >
            Retry
          </button>
        </div>
      )}

      {loading ? (
        <div className="py-16 flex items-center justify-center gap-2 text-sm text-[#C8B99A]">
          <Loader2 className="w-5 h-5 animate-spin text-[#C8B99A]" />
          Loading verified products...
        </div>
      ) : items.length === 0 ? (
        <div className="py-14 text-center rounded-2xl bg-[#252525] border border-[#C8B99A]/15">
          <div className="font-semibold text-[#F3EFE7]">No verified match found</div>
          <p className="text-xs text-[#A9A39A] mt-1">
            No catalogue product satisfies all active filters. Try relaxing price or attribute constraints.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {items.map((p, idx) => (
            <ProductCard key={p.product_id || `disc-${idx}`} product={p} />
          ))}
        </div>
      )}

      {/* Pagination */}
      {total > PAGE_SIZE && (
        <div className="flex items-center justify-between pt-2">
          <button
            type="button"
            disabled={page === 0 || loading}
            onClick={() => runSearch(page - 1)}
            className="px-4 py-2 rounded-xl bg-[#252525] border border-[#C8B99A]/25 text-xs font-semibold text-[#C8B99A] hover:border-[#C8B99A] hover:text-[#F3EFE7] disabled:opacity-40 transition-colors"
          >
            Previous
          </button>
          <span className="text-xs font-mono text-[#A9A39A]">
            Page {page + 1} of {Math.ceil(total / PAGE_SIZE)}
          </span>
          <button
            type="button"
            disabled={(page + 1) * PAGE_SIZE >= total || loading}
            onClick={() => runSearch(page + 1)}
            className="px-4 py-2 rounded-xl bg-[#252525] border border-[#C8B99A]/25 text-xs font-semibold text-[#C8B99A] hover:border-[#C8B99A] hover:text-[#F3EFE7] disabled:opacity-40 transition-colors"
          >
            Next
          </button>
        </div>
      )}
    </div>
  )
}
