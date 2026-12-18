import React from 'react'

interface BrandLogoProps {
  compact?: boolean
  darkSurface?: boolean
  tone?: 'amber' | 'champagne'
}

export const BrandLogo: React.FC<BrandLogoProps> = ({ compact = false }) => {
  return (
    <div className="flex items-center gap-2.5 select-none">
      <div className="w-9 h-9 rounded-xl bg-[#252525] border border-[#C8B99A]/30 flex items-center justify-center shadow-sm shadow-black/50">
        <svg viewBox="0 0 28 28" className="w-5 h-5" fill="none" aria-hidden="true">
          <path
            d="M5 7h3l2.2 10.2a1.5 1.5 0 0 0 1.5 1.2h8.6a1.5 1.5 0 0 0 1.4-1.1L23.5 10H9.2"
            stroke="#F3EFE7"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <path
            d="M13.5 13.5l2.1 2.1 4.2-4.2"
            stroke="#C8B99A"
            strokeWidth="2.2"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <circle cx="12" cy="22.5" r="1.5" fill="#C8B99A" />
          <circle cx="20" cy="22.5" r="1.5" fill="#C8B99A" />
        </svg>
      </div>
      {!compact && (
        <div className="leading-tight">
          <div className="font-display font-bold tracking-tight text-lg text-[#F3EFE7]">
            NOCAP <span className="text-[#C8B99A]">CART</span>
          </div>
          <div className="text-[10px] font-medium tracking-wider uppercase text-[#A9A39A]">
            No Cap. Just Verified Shopping.
          </div>
        </div>
      )}
    </div>
  )
}
