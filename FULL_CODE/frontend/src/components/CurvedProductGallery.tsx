import React, { useState } from 'react'

export interface GalleryItem {
  id: string
  category: string
  subtitle: string
  image: string
  tiltDeg: number
  arcOffsetPx: number
}

const GALLERY_ITEMS: GalleryItem[] = [
  {
    id: 'smartphones',
    category: 'Smartphones',
    subtitle: 'Mobile Devices',
    image: '/gallery/smartphones.jpg',
    tiltDeg: 7,
    arcOffsetPx: 14,
  },
  {
    id: 'laptops',
    category: 'Laptops',
    subtitle: 'Precision Compute',
    image: '/gallery/laptops.jpg',
    tiltDeg: 4,
    arcOffsetPx: 4,
  },
  {
    id: 'headphones',
    category: 'Headphones',
    subtitle: 'Studio Acoustics',
    image: '/gallery/headphones.jpg',
    tiltDeg: 1.5,
    arcOffsetPx: -4,
  },
  {
    id: 'watches',
    category: 'Watches',
    subtitle: 'Timepieces',
    image: '/gallery/watches.jpg',
    tiltDeg: 0,
    arcOffsetPx: -8,
  },
  {
    id: 'fashion',
    category: 'Fashion',
    subtitle: 'Tailored Apparel',
    image: '/gallery/fashion.jpg',
    tiltDeg: -1.5,
    arcOffsetPx: -4,
  },
  {
    id: 'appliances',
    category: 'Home Appliances',
    subtitle: 'Living & Kitchen',
    image: '/gallery/appliances.jpg',
    tiltDeg: -4,
    arcOffsetPx: 4,
  },
  {
    id: 'accessories',
    category: 'Accessories',
    subtitle: 'Everyday Carry',
    image: '/gallery/accessories.jpg',
    tiltDeg: -7,
    arcOffsetPx: 14,
  },
]

interface CurvedProductGalleryProps {
  onSelectCategory?: () => void
}

export const CurvedProductGallery: React.FC<CurvedProductGalleryProps> = ({ onSelectCategory }) => {
  const [pointer, setPointer] = useState({ x: 0, y: 0 })
  const [failedImages, setFailedImages] = useState<Record<string, boolean>>({})

  const handleMouseMove = (e: React.MouseEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect()
    const nx = (e.clientX - rect.left) / rect.width - 0.5
    const ny = (e.clientY - rect.top) / rect.height - 0.5
    setPointer({ x: nx, y: ny })
  }

  const handleMouseLeave = () => {
    setPointer({ x: 0, y: 0 })
  }

  // Seamless loop pairs
  const trackItems = [...GALLERY_ITEMS, ...GALLERY_ITEMS]

  return (
    <div
      className="relative w-full overflow-hidden py-10 sm:py-14 select-none"
      onMouseMove={handleMouseMove}
      onMouseLeave={handleMouseLeave}
    >
      {/* Subtle warm radial horizon backlight behind the curved ribbon */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-0 top-1/2 -translate-y-1/2 h-64 mx-auto max-w-5xl rounded-full opacity-55 blur-3xl nocap-orb-glow"
        style={{
          background:
            'radial-gradient(ellipse at center, rgba(209, 106, 46, 0.24) 0%, rgba(185, 87, 36, 0.08) 45%, transparent 72%)',
        }}
      />

      {/* Curved structural hairline arc */}
      <svg
        aria-hidden="true"
        viewBox="0 0 1440 120"
        fill="none"
        className="pointer-events-none absolute inset-x-0 top-4 w-full h-24 opacity-40"
        preserveAspectRatio="none"
      >
        <path
          d="M0 108 Q720 6 1440 108"
          stroke="url(#nocapArcGrad)"
          strokeWidth="1"
        />
        <defs>
          <linearGradient id="nocapArcGrad" x1="0" y1="0" x2="1440" y2="0" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#E8D5BD" stopOpacity="0" />
            <stop offset="28%" stopColor="#D16A2E" stopOpacity="0.45" />
            <stop offset="50%" stopColor="#FAF5ED" stopOpacity="0.6" />
            <stop offset="72%" stopColor="#D16A2E" stopOpacity="0.45" />
            <stop offset="100%" stopColor="#E8D5BD" stopOpacity="0" />
          </linearGradient>
        </defs>
      </svg>

      {/* Left and right gradient vignettes */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-y-0 left-0 w-16 sm:w-28 lg:w-44 z-20"
        style={{ background: 'linear-gradient(90deg, #12110F 12%, rgba(18,17,15,0) 100%)' }}
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-y-0 right-0 w-16 sm:w-28 lg:w-44 z-20"
        style={{ background: 'linear-gradient(270deg, #12110F 12%, rgba(18,17,15,0) 100%)' }}
      />

      {/* 3D Perspective Stage */}
      <div
        className="nocap-ribbon-stage relative z-10"
        style={{
          transform: `rotateX(${(-pointer.y * 2.5).toFixed(2)}deg) rotateY(${(pointer.x * 3.5).toFixed(2)}deg)`,
          transition: 'transform 280ms cubic-bezier(0.22, 1, 0.36, 1)',
        }}
      >
        <div className="nocap-ribbon-track flex items-center gap-5 sm:gap-7 px-4">
          {trackItems.map((item, idx) => {
            const isDuplicate = idx >= GALLERY_ITEMS.length
            const imgFailed = failedImages[item.id]

            return (
              <button
                key={`${item.id}-${idx}`}
                type="button"
                tabIndex={isDuplicate ? -1 : 0}
                aria-hidden={isDuplicate ? 'true' : undefined}
                onClick={onSelectCategory}
                style={{
                  transform: `perspective(960px) rotateY(${item.tiltDeg}deg) translateY(${item.arcOffsetPx}px)`,
                }}
                className="group relative flex-shrink-0 w-[210px] sm:w-[250px] lg:w-[276px] aspect-[4/5] rounded-2xl overflow-hidden text-left bg-[#1C1815] border border-[#E8D5BD]/12 shadow-[0_24px_60px_rgba(0,0,0,0.68)] transition-all duration-500 ease-out hover:-translate-y-3 hover:scale-[1.03] hover:border-[#D16A2E]/55 hover:shadow-[0_32px_70px_rgba(209,106,46,0.18),0_20px_50px_rgba(0,0,0,0.85)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[#D16A2E]"
              >
                {!imgFailed ? (
                  <img
                    src={item.image}
                    alt={`${item.category} showcase`}
                    loading="eager"
                    draggable={false}
                    onError={() => setFailedImages((prev) => ({ ...prev, [item.id]: true }))}
                    className="h-full w-full object-cover object-center transition-transform duration-700 ease-out group-hover:scale-105 brightness-95 group-hover:brightness-105"
                  />
                ) : (
                  <div className="h-full w-full flex flex-col items-center justify-center bg-gradient-to-br from-[#25211D] via-[#1C1815] to-[#12110F] p-6">
                    <div className="h-14 w-14 rounded-2xl border border-[#D16A2E]/40 bg-[#D16A2E]/10 flex items-center justify-center text-[#D16A2E] mb-3">
                      <span className="font-mono text-xs uppercase tracking-widest">
                        {item.category.slice(0, 2)}
                      </span>
                    </div>
                    <span className="text-sm font-medium text-[#FAF5ED]">{item.category}</span>
                  </div>
                )}

                {/* Warm dark glass vignette */}
                <div
                  aria-hidden="true"
                  className="absolute inset-0 bg-gradient-to-t from-[#12110F]/95 via-[#12110F]/25 to-transparent opacity-90 group-hover:opacity-80 transition-opacity duration-500"
                />

                {/* Top corner editorial marker */}
                <div className="absolute top-3.5 left-3.5 right-3.5 flex items-center justify-between">
                  <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-[#12110F]/70 backdrop-blur-md border border-[#E8D5BD]/15 text-[10px] font-mono uppercase tracking-[0.16em] text-[#E8D5BD]">
                    <span className="h-1.5 w-1.5 rounded-full bg-[#D16A2E]" />
                    {item.subtitle}
                  </span>
                </div>

                {/* Bottom title plate */}
                <div className="absolute inset-x-0 bottom-0 p-4 sm:p-5 flex items-end justify-between gap-2">
                  <div>
                    <div className="font-serif text-lg sm:text-xl font-semibold text-[#FAF5ED] tracking-tight group-hover:text-[#D16A2E] transition-colors duration-300">
                      {item.category}
                    </div>
                  </div>
                  <span className="inline-flex h-8 w-8 items-center justify-center rounded-full border border-[#E8D5BD]/20 bg-[#25211D]/80 text-[#E8D5BD] transition-all duration-300 group-hover:bg-[#D16A2E] group-hover:border-[#D16A2E] group-hover:text-[#FAF5ED] group-hover:translate-x-0.5">
                    <svg className="h-3.5 w-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                      <path strokeLinecap="round" strokeLinejoin="round" d="M5 12h14m-6-6 6 6-6 6" />
                    </svg>
                  </span>
                </div>
              </button>
            )
          })}
        </div>
      </div>

      {/* Curved bottom ground reflection line */}
      <svg
        aria-hidden="true"
        viewBox="0 0 1440 80"
        fill="none"
        className="pointer-events-none mx-auto mt-2 w-full max-w-6xl h-10 opacity-35"
        preserveAspectRatio="none"
      >
        <path
          d="M40 12 Q720 76 1400 12"
          stroke="url(#nocapBottomArc)"
          strokeWidth="1"
        />
        <defs>
          <linearGradient id="nocapBottomArc" x1="40" y1="0" x2="1400" y2="0" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#E8D5BD" stopOpacity="0" />
            <stop offset="50%" stopColor="#D16A2E" stopOpacity="0.65" />
            <stop offset="100%" stopColor="#E8D5BD" stopOpacity="0" />
          </linearGradient>
        </defs>
      </svg>
    </div>
  )
}
