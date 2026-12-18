import React, { useEffect, useRef, useState } from 'react'
import {
  CheckCircle2,
  GitCompare,
  HelpCircle,
  Loader2,
  MessageSquare,
  Plus,
  Trash2,
} from 'lucide-react'
import { useApp } from '../context/AppContext'
import { api } from '../services/api'
import type { CompareResponse, Product } from '../types'

export const ComparisonPage: React.FC = () => {
  const {
    compareSessionId,
    compareList,
    preloadedCompareResult,
    addToCompare,
    removeFromCompare,
    clearCompare,
    submitChatQuery,
    setView,
  } = useApp()
  const [result, setResult] = useState<CompareResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [quickQuery, setQuickQuery] = useState('')
  const [quickHits, setQuickHits] = useState<Product[]>([])
  const activeReqIdRef = useRef(0)

  useEffect(() => {
    setQuickQuery('')
    setQuickHits([])
    setError(null)
    if (compareList.length < 2) {
      setResult(null)
    }
  }, [compareSessionId, compareList.length])

  useEffect(() => {
    const ids = compareList
      .map((p) => p.product_id)
      .filter((id): id is string => Boolean(id && id.trim()))

    const reqId = ++activeReqIdRef.current
    if (ids.length < 2) {
      setResult(null)
      setLoading(false)
      return
    }

    if (
      preloadedCompareResult &&
      preloadedCompareResult.products.length === ids.length &&
      ids.every((id, idx) => preloadedCompareResult.products[idx]?.product_id === id)
    ) {
      setResult(preloadedCompareResult)
      setLoading(false)
      setError(null)
      return
    }

    // Discard stale previous results immediately while loading the new comparison
    setResult(null)
    setLoading(true)
    setError(null)

    const controller = new AbortController()
    let cancelled = false

    api
      .compareProducts(ids, null, null, controller.signal)
      .then((res) => {
        if (cancelled || reqId !== activeReqIdRef.current) return
        setResult(res)
      })
      .catch((err) => {
        if (cancelled || reqId !== activeReqIdRef.current) return
        if (err instanceof DOMException && err.name === 'AbortError') return
        setError(err instanceof Error ? err.message : 'Comparison failed')
      })
      .finally(() => {
        if (cancelled || reqId !== activeReqIdRef.current) return
        setLoading(false)
      })

    return () => {
      cancelled = true
      controller.abort()
    }
  }, [compareSessionId, compareList, preloadedCompareResult])

  const searchQuickAdd = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!quickQuery.trim()) return
    setError(null)
    try {
      const res = await api.searchProducts({ query: quickQuery.trim(), limit: 6 })
      setQuickHits(res.items)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to search products')
    }
  }

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-[#F3EFE7] flex items-center gap-2">
            <GitCompare className="w-6 h-6 text-[#C8B99A]" />
            Deterministic Product Comparison
          </h1>
          <p className="text-sm text-[#A9A39A]">
            Side-by-side verified attribute comparison — missing attributes are marked honestly and never penalized
          </p>
        </div>

        <div className="flex items-center gap-2">
          {result && (
            <button
              type="button"
              onClick={() => {
                const ids = compareList
                  .map((p) => p.product_id)
                  .filter((id): id is string => Boolean(id && id.trim()))
                if (ids.length >= 2) {
                  submitChatQuery(`Compare ${ids.join(' vs ')}`)
                }
              }}
              className="px-4 py-2 rounded-xl bg-[#C8B99A] hover:bg-[#F3EFE7] text-[#151515] text-xs font-semibold inline-flex items-center gap-1.5 transition-colors"
            >
              <MessageSquare className="w-3.5 h-3.5" />
              Ask Assistant About Comparison
            </button>
          )}
          {compareList.length > 0 && (
            <button
              type="button"
              onClick={clearCompare}
              className="px-3.5 py-2 rounded-xl bg-[#252525] border border-[#C8B99A]/50 text-[#C8B99A] hover:bg-[#C8B99A] hover:text-[#151515] text-xs font-semibold inline-flex items-center gap-1 transition-colors"
            >
              <Trash2 className="w-3.5 h-3.5" />
              Clear ({compareList.length})
            </button>
          )}
        </div>
      </div>

      {/* Quick Product Picker */}
      <div className="rounded-2xl bg-[#252525] border border-[#C8B99A]/15 p-4 space-y-3 shadow-md shadow-black/30">
        <form onSubmit={searchQuickAdd} className="flex flex-wrap gap-2">
          <input
            type="text"
            value={quickQuery}
            onChange={(e) => setQuickQuery(e.target.value)}
            placeholder="Search products to add to comparison (e.g. kettle, running shoes, earbuds)..."
            className="flex-1 min-w-[240px] px-3.5 py-2 rounded-xl bg-[#151515] border border-[#C8B99A]/20 text-sm text-[#F3EFE7] placeholder-[#A9A39A] focus:border-[#C8B99A] focus:outline-none"
          />
          <button
            type="submit"
            className="px-4 py-2 rounded-xl bg-[#C8B99A] hover:bg-[#F3EFE7] text-[#151515] text-xs font-semibold transition-colors"
          >
            Find Products
          </button>
          <button
            type="button"
            onClick={() => setView('discover')}
            className="px-4 py-2 rounded-xl bg-[#151515] border border-[#C8B99A]/25 text-xs font-semibold text-[#C8B99A] hover:border-[#C8B99A] hover:text-[#F3EFE7] transition-colors"
          >
            Browse Full Catalogue
          </button>
        </form>

        {quickHits.length > 0 && (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
            {quickHits.map((p, idx) => {
              const pid = p.product_id?.trim() || null
              const added = Boolean(pid && compareList.some((x) => x.product_id === pid))
              return (
                <div
                  key={pid || `quick-${idx}`}
                  className="p-2.5 rounded-xl bg-[#151515] border border-[#C8B99A]/15 flex items-center justify-between gap-2"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5 min-w-0">
                      <span className="text-[10px] uppercase tracking-wide text-[#A9A39A] truncate">{p.brand}</span>
                      <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-[#252525] border border-[#C8B99A]/25 text-[#C8B99A] shrink-0">
                        {pid || 'Not specified in catalogue'}
                      </span>
                    </div>
                    <div className="text-xs font-semibold truncate text-[#F3EFE7] mt-0.5">{p.title}</div>
                    <div className="text-xs font-bold text-[#C8B99A]">₹{p.price_inr.toLocaleString('en-IN')}</div>
                  </div>
                  <button
                    type="button"
                    disabled={!pid}
                    onClick={() => (pid ? (added ? removeFromCompare(pid) : addToCompare(p)) : undefined)}
                    className={`px-2.5 py-1.5 rounded-lg text-xs font-semibold shrink-0 inline-flex items-center gap-1 transition-colors disabled:opacity-45 disabled:cursor-not-allowed ${
                      added
                        ? 'bg-[#252525] text-[#C8B99A] border border-[#C8B99A]/50'
                        : 'bg-[#C8B99A] hover:bg-[#F3EFE7] text-[#151515]'
                    }`}
                  >
                    <Plus className="w-3.5 h-3.5" />
                    {added ? 'Added' : 'Add'}
                  </button>
                </div>
              )
            })}
          </div>
        )}
      </div>

      {compareList.length < 2 ? (
        <div className="p-10 rounded-2xl bg-[#252525] border border-[#C8B99A]/15 text-center">
          <div className="text-sm font-semibold text-[#F3EFE7]">
            Select at least 2 products to compare ({compareList.length}/2 selected).
          </div>
          <p className="text-xs text-[#A9A39A] mt-1">
            Use the quick search above or click &ldquo;Add to Compare&rdquo; inside a product&apos;s details view.
          </p>
        </div>
      ) : loading ? (
        <div className="py-12 flex items-center justify-center gap-2 text-sm text-[#C8B99A]">
          <Loader2 className="w-5 h-5 animate-spin text-[#C8B99A]" />
          Computing deterministic field comparison...
        </div>
      ) : error ? (
        <div className="p-4 rounded-xl bg-[#252525] border border-[#C8B99A]/60 text-sm text-[#F3EFE7]">{error}</div>
      ) : result ? (
        <div className="space-y-4">
          {/* Implementation 3: COMPARISON INTELLIGENCE & WHAT WE COULDN'T VERIFY */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="rounded-2xl bg-[#252525] border border-[#C8B99A]/20 p-4 space-y-2.5">
              <div className="text-xs font-bold uppercase tracking-wider text-[#C8B99A]">
                Comparison Intelligence
              </div>

              <div className="space-y-1.5">
                {(result.comparison_intelligence?.length
                  ? result.comparison_intelligence
                  : result.summary_points
                ).map((pt, i) => (
                  <div key={i} className="text-xs sm:text-sm text-[#F3EFE7] font-medium flex items-start gap-2">
                    <CheckCircle2 className="w-3.5 h-3.5 text-[#C8B99A] shrink-0 mt-0.5" />
                    <span>{pt}</span>
                  </div>
                ))}
              </div>
              <div className="text-[11px] text-[#A9A39A] pt-1">{result.evidence_note}</div>
            </div>

            <div className="rounded-2xl bg-[#252525] border border-[#C8B99A]/20 p-4 space-y-2">
              <div className="text-xs font-bold uppercase tracking-wider text-[#C8B99A]">
                What We Couldn&apos;t Verify
              </div>
              {!result.unverified_specs || result.unverified_specs.length === 0 ? (
                <p className="text-xs text-[#A9A39A]">
                  All compared attributes in this product group are documented in the catalogue.
                </p>
              ) : (
                <div className="space-y-1.5 max-h-48 overflow-y-auto pr-1">
                  {result.unverified_specs.map((u) => (
                    <div
                      key={u.field}
                      className="flex items-start justify-between gap-2 text-xs bg-[#151515] border border-[#C8B99A]/10 px-3 py-2 rounded-xl"
                    >
                      <span className="text-[#F3EFE7] font-medium flex items-center gap-1.5">
                        <HelpCircle className="w-3.5 h-3.5 text-[#C8B99A] shrink-0" />
                        {u.label}
                      </span>
                      <span className="text-[#A9A39A] text-right">{u.note}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* Table */}
          <div className="overflow-x-auto rounded-2xl border border-[#C8B99A]/20 bg-[#252525]">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#151515] text-[#F3EFE7] border-b border-[#C8B99A]/20">
                <tr>
                  <th className="p-3.5 font-semibold min-w-[160px] text-[#C8B99A]">Specification</th>
                  {result.products.map((p, idx) => {
                    const pid = p.product_id?.trim() || null
                    return (
                      <th key={pid || `cmp-col-${idx}`} className="p-3.5 min-w-[200px]">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-[11px] uppercase tracking-wide text-[#C8B99A]">{p.brand} · {p.sub_category}</span>
                          <button
                            type="button"
                            onClick={() => (pid ? removeFromCompare(pid) : undefined)}
                            className="text-[11px] text-[#C8B99A] hover:text-[#F3EFE7] hover:underline"
                          >
                            Remove
                          </button>
                        </div>
                        <div className="mt-1">
                          <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-[#252525] border border-[#C8B99A]/30 text-[#C8B99A]">
                            {pid || 'Not specified in catalogue'}
                          </span>
                        </div>
                        <div className="font-semibold text-sm mt-1 text-[#F3EFE7]">{p.title}</div>
                      </th>
                    )
                  })}
                </tr>
              </thead>
              <tbody className="divide-y divide-[#C8B99A]/10">
                {result.rows.map((row) => (
                  <tr key={row.field} className={row.values_differ ? 'bg-[#151515]/55' : ''}>
                    <td className="p-3 font-semibold text-[#C8B99A]">{row.label}</td>
                    {result.products.map((p, idx) => {
                      const pid = p.product_id?.trim() || ''
                      const v = pid ? row.values[pid] : 'Not specified in catalogue.'
                      const missing = v === 'Not specified in catalogue.'
                      let formatted: string
                      if (missing) formatted = 'Not specified in catalogue.'
                      else if (row.field === 'price_inr' || row.field === 'mrp_inr' || row.field === 'discount_inr')
                        formatted = `₹${Number(v).toLocaleString('en-IN')}`
                      else if (Array.isArray(v)) formatted = v.join(', ')
                      else if (typeof v === 'boolean') formatted = v ? 'Yes' : 'No'
                      else formatted = String(v)
                      return (
                        <td
                          key={pid || `cmp-cell-${row.field}-${idx}`}
                          className={`p-3 ${missing ? 'italic text-[#A9A39A]' : 'font-medium text-[#F3EFE7]'}`}
                        >
                          {formatted}
                        </td>
                      )
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}
    </div>
  )
}
