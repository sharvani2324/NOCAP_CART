import React, { useEffect, useState } from 'react'
import {
  CheckCircle2,
  ExternalLink,
  GitCompare,
  HelpCircle,
  MessageSquare,
  ShieldCheck,
  Sparkles,
  Star,
  X,
} from 'lucide-react'
import { useApp } from '../context/AppContext'
import { api } from '../services/api'
import type { Product } from '../types'

const MISSING_TEXT = 'Not specified in catalogue'

function formatText(value: unknown): string {
  if (value === null || value === undefined) return MISSING_TEXT
  if (typeof value === 'string') {
    const trimmed = value.trim()
    return trimmed ? trimmed : MISSING_TEXT
  }
  if (typeof value === 'boolean') return value ? 'Yes (true)' : 'No (false)'
  if (Array.isArray(value)) {
    const items = value.map((item) => String(item).trim()).filter(Boolean)
    return items.length > 0 ? items.join(', ') : MISSING_TEXT
  }
  return String(value)
}

function formatStockStatus(status?: string | null): { label: string; cls: string } {
  const clean = status?.trim().toLowerCase()
  if (!clean || clean === 'unknown' || clean === 'not_specified' || clean === 'unavailable') {
    return {
      label: MISSING_TEXT,
      cls: 'bg-[#151515] text-[#A9A39A] border-[#A9A39A]/30',
    }
  }
  if (clean === 'in_stock') {
    return {
      label: 'In Stock',
      cls: 'bg-[#C8B99A]/15 text-[#C8B99A] border-[#C8B99A]/40',
    }
  }
  if (clean === 'low_stock') {
    return {
      label: 'Low Stock',
      cls: 'bg-[#C8B99A]/20 text-[#F3EFE7] border-[#C8B99A]/60',
    }
  }
  if (clean === 'out_of_stock') {
    return {
      label: 'Out of Stock',
      cls: 'bg-[#151515] text-[#A9A39A] border-[#A9A39A]/35',
    }
  }
  return {
    label: clean.replace(/_/g, ' '),
    cls: 'bg-[#151515] text-[#F3EFE7] border-[#C8B99A]/25',
  }
}

export const ProductDetailModal: React.FC = () => {
  const {
    inspectedProduct,
    setInspectedProduct,
    addToCompare,
    removeFromCompare,
    compareList,
    askAboutProduct,
  } = useApp()

  const [detailProduct, setDetailProduct] = useState<Product | null>(inspectedProduct)

  useEffect(() => {
    setDetailProduct(inspectedProduct)
    const pid = inspectedProduct?.product_id?.trim()
    if (!inspectedProduct || !pid) return

    let cancelled = false
    api
      .getProduct(pid)
      .then((fresh) => {
        if (cancelled) return
        setDetailProduct({
          ...fresh,
          verification: inspectedProduct.verification ?? fresh.verification ?? null,
          match_explanation: inspectedProduct.match_explanation ?? fresh.match_explanation ?? null,
        })
      })
      .catch(() => {
        // Keep the verified search/chat record already loaded on failure
      })

    return () => {
      cancelled = true
    }
  }, [inspectedProduct])

  useEffect(() => {
    if (!inspectedProduct) return
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setInspectedProduct(null)
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [inspectedProduct, setInspectedProduct])

  if (!inspectedProduct || !detailProduct) return null

  const p = detailProduct
  const pid = p.product_id?.trim() || null
  const isComparing = Boolean(pid && compareList.some((x) => x.product_id === pid))
  const stockBadge = formatStockStatus(p.stock_status)

  const hasPrice = p.price_inr !== null && p.price_inr !== undefined && !Number.isNaN(p.price_inr)
  const hasMrp = p.mrp_inr !== null && p.mrp_inr !== undefined && !Number.isNaN(p.mrp_inr) && p.mrp_inr > 0
  const hasDiscount = (p.discount_inr ?? 0) > 0 || (p.discount_percent ?? 0) > 0

  const discountDisplay = hasDiscount
    ? `₹${(p.discount_inr ?? 0).toLocaleString('en-IN')} (${p.discount_percent ?? 0}% off)`
    : hasMrp && hasPrice && p.mrp_inr === p.price_inr
    ? '0% (No active discount)'
    : MISSING_TEXT

  const ratingDisplay =
    p.rating !== null && p.rating !== undefined
      ? `${Number(p.rating).toFixed(1)} / 5 (${p.review_count ?? 0} reviews)`
      : (p.review_count ?? 0) > 0
      ? `${MISSING_TEXT} (${p.review_count} reviews)`
      : MISSING_TEXT

  const attrEntries = Object.entries(p.attributes || {})
  const verification = p.verification
  const matchExp = p.match_explanation

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="product-detail-title"
      onClick={(e) => {
        if (e.target === e.currentTarget) setInspectedProduct(null)
      }}
      className="fixed inset-0 z-50 bg-[#151515]/85 backdrop-blur-sm flex items-center justify-center p-3 sm:p-5"
    >
      <div className="w-full max-w-3xl max-h-[90vh] overflow-y-auto rounded-2xl bg-[#252525] border border-[#C8B99A]/25 shadow-2xl shadow-black/75 text-[#F3EFE7]">
        {/* Sticky Header */}
        <div className="sticky top-0 z-10 bg-[#151515]/95 backdrop-blur-md border-b border-[#C8B99A]/15 text-[#F3EFE7] px-5 sm:px-6 py-4 flex items-start justify-between gap-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2 mb-1.5">
              <span className="font-mono text-xs px-2 py-0.5 rounded bg-[#C8B99A] text-[#151515] font-semibold">
                {formatText(p.product_id)}
              </span>
              <span className="text-xs font-semibold uppercase tracking-wider text-[#C8B99A]">
                {formatText(p.brand)}
              </span>
              <span className="text-xs text-[#A9A39A]">
                {formatText(p.category)} › {formatText(p.sub_category)}
              </span>
            </div>
            <h2 id="product-detail-title" className="text-lg sm:text-xl font-bold text-[#F3EFE7] leading-snug">
              {formatText(p.title)}
            </h2>
          </div>

          <button
            type="button"
            onClick={() => setInspectedProduct(null)}
            className="shrink-0 inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl bg-[#252525] border border-[#C8B99A]/25 text-xs font-semibold text-[#C8B99A] hover:border-[#C8B99A] hover:text-[#F3EFE7] transition-colors"
            aria-label="Close details"
          >
            <X className="w-4 h-4" />
            <span className="hidden sm:inline">Close</span>
          </button>
        </div>

        {/* Body */}
        <div className="p-5 sm:p-6 space-y-6">
          {/* Pricing, Stock, Rating Summary Cards */}
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
            <div className="p-3 rounded-xl bg-[#151515] border border-[#C8B99A]/15">
              <div className="text-[11px] uppercase text-[#A9A39A] font-semibold">Price</div>
              <div className="text-xl font-bold text-[#C8B99A] mt-0.5">
                {hasPrice ? `₹${p.price_inr.toLocaleString('en-IN')}` : MISSING_TEXT}
              </div>
            </div>

            <div className="p-3 rounded-xl bg-[#151515] border border-[#C8B99A]/15">
              <div className="text-[11px] uppercase text-[#A9A39A] font-semibold">MRP</div>
              <div className="text-base font-semibold text-[#F3EFE7] mt-1">
                {hasMrp ? `₹${p.mrp_inr.toLocaleString('en-IN')}` : MISSING_TEXT}
              </div>
            </div>

            <div className="p-3 rounded-xl bg-[#151515] border border-[#C8B99A]/15">
              <div className="text-[11px] uppercase text-[#A9A39A] font-semibold">Discount</div>
              <div className="text-xs font-semibold text-[#F3EFE7] mt-1.5">{discountDisplay}</div>
            </div>

            <div className="p-3 rounded-xl bg-[#151515] border border-[#C8B99A]/15">
              <div className="text-[11px] uppercase text-[#A9A39A] font-semibold mb-1.5">Stock</div>
              <span className={`inline-block text-xs font-semibold px-2.5 py-0.5 rounded-full border ${stockBadge.cls}`}>
                {stockBadge.label}
              </span>
            </div>

            <div className="p-3 rounded-xl bg-[#151515] border border-[#C8B99A]/15 col-span-2 sm:col-span-1">
              <div className="text-[11px] uppercase text-[#A9A39A] font-semibold">Rating &amp; Reviews</div>
              <div className="text-xs font-semibold text-[#F3EFE7] mt-1.5 flex items-center gap-1.5">
                <Star className="w-3.5 h-3.5 text-[#C8B99A] fill-[#C8B99A]/35 shrink-0" />
                <span>{ratingDisplay}</span>
              </div>
            </div>
          </div>

          {/* Core Catalogue Identity Metadata */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 text-xs">
            <div className="px-3.5 py-2.5 rounded-xl bg-[#151515] border border-[#C8B99A]/15 flex items-center justify-between gap-2">
              <span className="text-[#A9A39A]">Brand</span>
              <span className="font-semibold text-[#F3EFE7] text-right">{formatText(p.brand)}</span>
            </div>
            <div className="px-3.5 py-2.5 rounded-xl bg-[#151515] border border-[#C8B99A]/15 flex items-center justify-between gap-2">
              <span className="text-[#A9A39A]">Category</span>
              <span className="font-semibold text-[#F3EFE7] text-right">{formatText(p.category)}</span>
            </div>
            <div className="px-3.5 py-2.5 rounded-xl bg-[#151515] border border-[#C8B99A]/15 flex items-center justify-between gap-2">
              <span className="text-[#A9A39A]">Subcategory</span>
              <span className="font-semibold text-[#F3EFE7] text-right">{formatText(p.sub_category)}</span>
            </div>
          </div>

          {/* Product Description */}
          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[#A9A39A] mb-1.5">
              Product Description
            </h3>
            <p className="text-sm text-[#F3EFE7]/90 leading-relaxed bg-[#151515] p-3.5 rounded-xl border border-[#C8B99A]/15">
              {formatText(p.description)}
            </p>
          </div>

          {/* Why This Product Matches */}
          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[#C8B99A] mb-2 flex items-center gap-1.5">
              <Sparkles className="w-3.5 h-3.5" />
              Why This Product Matches
            </h3>
            {matchExp && (matchExp.matched_reasons.length > 0 || matchExp.unverified_requirements.length > 0) ? (
              <div className="rounded-xl bg-[#151515] border border-[#C8B99A]/15 p-3.5 space-y-2.5 text-xs">
                {matchExp.matched_reasons.length > 0 && (
                  <div className="space-y-1.5">
                    {matchExp.matched_reasons.map((m, idx) => (
                      <div key={`${m.requirement}-${idx}`} className="flex items-start gap-2 text-[#F3EFE7]/95">
                        <CheckCircle2 className="w-3.5 h-3.5 text-[#C8B99A] shrink-0 mt-0.5" />
                        <span>
                          <span className="text-[#C8B99A] font-semibold">{m.requirement}:</span> {m.detail}
                        </span>
                      </div>
                    ))}
                  </div>
                )}

                {matchExp.unverified_requirements.length > 0 && (
                  <div className="pt-2 border-t border-[#C8B99A]/10 space-y-1">
                    <div className="text-[11px] font-semibold uppercase tracking-wider text-[#A9A39A]">
                      Unverified Requirements
                    </div>
                    {matchExp.unverified_requirements.map((u, idx) => (
                      <div key={`${u.requirement}-${idx}`} className="flex items-start gap-2 text-[#A9A39A]">
                        <HelpCircle className="w-3.5 h-3.5 text-[#C8B99A] shrink-0 mt-0.5" />
                        <span>
                          {u.requirement}: {u.detail}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ) : (
              <div className="text-xs italic text-[#A9A39A] bg-[#151515] p-3 rounded-xl border border-[#C8B99A]/15">
                {MISSING_TEXT} (no active search filters or query constraints applied).
              </div>
            )}
          </div>

          {/* Verified Product Information (NO CAP VERIFICATION) */}
          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[#A9A39A] mb-2 flex items-center gap-1.5">
              <ShieldCheck className="w-3.5 h-3.5 text-[#C8B99A]" />
              Verified Product Information
            </h3>
            {verification ? (
              <div className="rounded-xl bg-[#151515] border border-[#C8B99A]/15 p-3.5 space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span className="font-bold tracking-wide text-[#F3EFE7]">
                    NO CAP VERIFIED · {verification.verified_count}/{verification.total_count}
                  </span>
                  <span className="text-[#C8B99A] font-medium">{verification.summary}</span>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5 pt-2 border-t border-[#C8B99A]/10 text-xs">
                  {verification.checks.map((chk) => (
                    <div
                      key={chk.key}
                      className="flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-lg bg-[#252525]/80"
                    >
                      <span className="text-[#A9A39A] flex items-center gap-1.5">
                        {chk.status === 'verified' ? (
                          <CheckCircle2 className="w-3.5 h-3.5 text-[#C8B99A] shrink-0" />
                        ) : (
                          <HelpCircle className="w-3.5 h-3.5 text-[#A9A39A] shrink-0" />
                        )}
                        {chk.label}
                      </span>
                      <span
                        className={`font-mono text-right truncate max-w-[160px] ${
                          chk.status === 'verified' ? 'text-[#F3EFE7]' : 'text-[#A9A39A] italic'
                        }`}
                      >
                        {chk.status === 'verified'
                          ? chk.value || 'Verified'
                          : MISSING_TEXT}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            ) : (
              <div className="text-xs italic text-[#A9A39A] bg-[#151515] p-3 rounded-xl border border-[#C8B99A]/15">
                {MISSING_TEXT}
              </div>
            )}
          </div>

          {/* All Product Specifications and Attributes */}
          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[#A9A39A] mb-2">
              All Product Specifications &amp; Attributes
            </h3>
            {attrEntries.length === 0 ? (
              <div className="text-sm italic text-[#A9A39A] bg-[#151515] p-3.5 rounded-xl border border-[#C8B99A]/15">
                {MISSING_TEXT}
              </div>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                {attrEntries.map(([k, v]) => (
                  <div
                    key={k}
                    className="flex items-center justify-between gap-3 px-3 py-2 rounded-lg bg-[#151515] border border-[#C8B99A]/15 text-xs"
                  >
                    <span className="text-[#A9A39A] font-medium capitalize">{k.replace(/_/g, ' ')}</span>
                    <span className="font-mono font-semibold text-[#C8B99A] text-right">
                      {formatText(v)}
                    </span>
                  </div>
                ))}
              </div>
            )}
            <div className="mt-2 flex items-center gap-1.5 text-[11px] text-[#A9A39A]">
              <ShieldCheck className="w-3.5 h-3.5 text-[#C8B99A] shrink-0" />
              <span>Attributes absent from this list remain {MISSING_TEXT.toLowerCase()} — never assumed.</span>
            </div>
          </div>

          {/* Action Bar */}
          <div className="pt-4 border-t border-[#C8B99A]/15 flex flex-wrap items-center justify-between gap-2.5">
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={!pid}
                onClick={() => askAboutProduct(p)}
                title={pid ? `Ask assistant about ${pid}` : 'Product ID unavailable in catalogue'}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-semibold bg-[#C8B99A] text-[#151515] hover:bg-[#F3EFE7] disabled:opacity-45 disabled:cursor-not-allowed transition-colors"
              >
                <MessageSquare className="w-4 h-4" />
                Ask About This Product
              </button>

              <button
                type="button"
                disabled={!pid}
                onClick={() => (pid ? (isComparing ? removeFromCompare(pid) : addToCompare(p)) : undefined)}
                title={pid ? undefined : 'Product ID unavailable in catalogue'}
                className={`inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-semibold border transition-colors disabled:opacity-45 disabled:cursor-not-allowed ${
                  isComparing
                    ? 'bg-[#C8B99A] text-[#151515] border-[#C8B99A]'
                    : 'bg-[#151515] text-[#C8B99A] border-[#C8B99A]/30 hover:border-[#C8B99A] hover:text-[#F3EFE7]'
                }`}
              >
                {isComparing ? <CheckCircle2 className="w-4 h-4" /> : <GitCompare className="w-4 h-4" />}
                {isComparing ? 'Remove from Compare' : 'Add to Compare'}
              </button>

              {p.retailer_url ? (
                <a
                  href={p.retailer_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-semibold bg-[#151515] text-[#F3EFE7] border border-[#C8B99A]/25 hover:border-[#C8B99A] hover:text-[#C8B99A] transition-colors"
                >
                  <ExternalLink className="w-4 h-4" />
                  Visit Retailer
                </a>
              ) : (
                <span className="inline-flex items-center px-3 py-2 rounded-xl text-xs italic text-[#A9A39A] bg-[#151515] border border-[#C8B99A]/15">
                  Retailer link: {MISSING_TEXT}
                </span>
              )}
            </div>

            <button
              type="button"
              onClick={() => setInspectedProduct(null)}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-semibold bg-[#151515] text-[#C8B99A] border border-[#C8B99A]/25 hover:border-[#C8B99A] hover:text-[#F3EFE7] transition-colors"
            >
              Close
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
