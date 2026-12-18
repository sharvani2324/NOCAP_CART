import React from 'react'
import { useApp } from '../context/AppContext'
import type { Product } from '../types'

interface ProductCardProps {
  product: Product
  compact?: boolean
}

export const ProductCard: React.FC<ProductCardProps> = React.memo(({ product, compact = false }) => {
  const { setInspectedProduct } = useApp()

  const pid = product.product_id?.trim() ? product.product_id.trim() : null
  const pidLabel = pid || 'Not specified in catalogue'
  const brandLabel = product.brand?.trim() ? product.brand : 'Not specified in catalogue'
  const titleLabel = product.title?.trim() ? product.title : 'Not specified in catalogue'
  const hasPrice = product.price_inr !== null && product.price_inr !== undefined && !Number.isNaN(product.price_inr)
  const priceLabel = hasPrice ? `₹${product.price_inr.toLocaleString('en-IN')}` : 'Not specified in catalogue'

  return (
    <button
      type="button"
      data-product-id={pid ?? ''}
      onClick={() => setInspectedProduct(product)}
      aria-label={`View details for ${titleLabel}${pid ? ` (${pid})` : ''}`}
      className={`group w-full h-full text-left rounded-2xl bg-[#252525] border border-[#C8B99A]/15 hover:border-[#C8B99A]/70 hover:bg-[#2C2C2C] hover:-translate-y-0.5 hover:shadow-lg hover:shadow-black/40 ${
        compact ? 'p-4' : 'p-5'
      } flex flex-col justify-between gap-4 shadow-md shadow-black/30 transition-all duration-200 cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-[#C8B99A]`}
    >
      <div className="space-y-1.5 min-w-0">
        <div className="flex items-center justify-between gap-2 min-w-0">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-[#A9A39A] truncate">
            {brandLabel}
          </div>
          <span
            className={`shrink-0 font-mono text-[10px] px-2 py-0.5 rounded border ${
              pid
                ? 'bg-[#151515] text-[#C8B99A] border-[#C8B99A]/25'
                : 'bg-[#151515] text-[#A9A39A] border-[#A9A39A]/25 italic'
            }`}
          >
            {pidLabel}
          </span>
        </div>
        <h3 className="text-base font-semibold text-[#F3EFE7] leading-snug line-clamp-2 group-hover:text-[#C8B99A] transition-colors">
          {titleLabel}
        </h3>
      </div>

      <div className="text-xl font-bold text-[#C8B99A] tracking-tight">
        {priceLabel}
      </div>
    </button>
  )
})
