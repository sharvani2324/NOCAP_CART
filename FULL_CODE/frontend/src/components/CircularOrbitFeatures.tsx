import React, { useEffect, useRef, useState } from 'react'

export interface OrbitFeatureItem {
  num: string
  heading: string
  description: string
  codeLabel: string
  visualType: 'discover' | 'verify' | 'trust'
}

export const ORBIT_FEATURES: OrbitFeatureItem[] = [
  {
    num: '01',
    heading: 'DISCOVER',
    description:
      'Find products that match your requirements across 5,000 catalogue items, budgets, materials, and Hinglish follow-ups.',
    codeLabel: 'CATALOGUE SEARCH',
    visualType: 'discover',
  },
  {
    num: '02',
    heading: 'VERIFY',
    description:
      'Check actual specifications, prices and policies. Missing attributes stay honestly unknown — never converted to false.',
    codeLabel: 'EVIDENCE CHECK',
    visualType: 'verify',
  },
  {
    num: '03',
    heading: 'TRUST',
    description:
      'Receive evidence-backed answers, clarification when variants differ, or honest refusals when facts cannot be verified.',
    codeLabel: 'ZERO HALLUCINATION',
    visualType: 'trust',
  },
]

const FeatureGeometricGlyph: React.FC<{ type: OrbitFeatureItem['visualType']; active: boolean }> = ({
  type,
  active,
}) => {
  const strokeCls = active ? 'text-[#C8B99A]' : 'text-[#A9A39A]/75'

  if (type === 'discover') {
    return (
      <div
        className={`relative h-14 w-14 rounded-full border ${
          active ? 'border-[#C8B99A]/55 bg-[#151515]' : 'border-[#A9A39A]/25 bg-[#151515]/80'
        } flex items-center justify-center transition-all duration-500`}
      >
        <div
          className={`absolute inset-1.5 rounded-full border border-dashed ${
            active ? 'border-[#C8B99A]/45 nocap-spin-slow' : 'border-[#A9A39A]/15'
          }`}
        />
        <svg
          className={`h-6 w-6 ${strokeCls} transition-colors duration-500`}
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.4"
        >
          <circle cx="12" cy="12" r="8.5" />
          <path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2" strokeLinecap="round" />
          <polygon
            points="15.2 8.8 13.1 13.1 8.8 15.2 10.9 10.9 15.2 8.8"
            strokeLinejoin="round"
            className={`origin-center transition-transform duration-700 ${active ? 'rotate-12' : 'rotate-0'}`}
          />
        </svg>
      </div>
    )
  }

  if (type === 'verify') {
    return (
      <div
        className={`relative h-14 w-14 rounded-full border ${
          active ? 'border-[#C8B99A]/55 bg-[#151515]' : 'border-[#A9A39A]/25 bg-[#151515]/80'
        } flex items-center justify-center transition-all duration-500`}
      >
        <div
          className={`absolute inset-2 rounded-full border ${
            active ? 'border-[#C8B99A]/30' : 'border-[#A9A39A]/15'
          }`}
        />
        <svg
          className={`h-6 w-6 ${strokeCls} transition-colors duration-500`}
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.4"
        >
          <rect x="4.5" y="4.5" width="15" height="15" rx="3" />
          <path d="M8.5 12.2 10.9 14.6 15.7 9.5" strokeLinecap="round" strokeLinejoin="round" />
          <path d="M4.5 9h2M17.5 15h2" strokeLinecap="round" />
        </svg>
      </div>
    )
  }

  return (
    <div
      className={`relative h-14 w-14 rounded-full border ${
        active
          ? 'border-[#C8B99A]/60 bg-[#151515] shadow-[0_0_28px_rgba(200,185,154,0.22)]'
          : 'border-[#A9A39A]/25 bg-[#151515]/80'
      } flex items-center justify-center transition-all duration-500`}
    >
      <svg
        className={`h-6 w-6 ${strokeCls} transition-colors duration-500`}
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.45"
      >
        <path
          d="M12 3.2 5.2 6.1v5.2c0 4.5 2.9 8.3 6.8 9.5 3.9-1.2 6.8-5 6.8-9.5V6.1L12 3.2Z"
          strokeLinejoin="round"
        />
        <path d="m9.2 12 1.9 1.9 3.8-3.8" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    </div>
  )
}

function easeInOutCubic(t: number): number {
  return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2
}

export const CircularOrbitFeatures: React.FC = () => {
  const [activeIndex, setActiveIndex] = useState<number>(0)
  const [displayAngle, setDisplayAngle] = useState<number>(0)
  const [orbitRadiusX, setOrbitRadiusX] = useState<number>(365)
  const [tilt, setTilt] = useState({ rx: 0, ry: 0, px: 50, py: 35 })

  const targetAngleRef = useRef<number>(0)
  const currentAngleRef = useRef<number>(0)
  const rafRef = useRef<number | null>(null)

  useEffect(() => {
    const updateRadius = () => {
      if (window.innerWidth >= 1280) setOrbitRadiusX(375)
      else if (window.innerWidth >= 1024) setOrbitRadiusX(315)
      else setOrbitRadiusX(235)
    }
    updateRadius()
    window.addEventListener('resize', updateRadius)
    return () => window.removeEventListener('resize', updateRadius)
  }, [])

  useEffect(() => {
    return () => {
      if (rafRef.current !== null) {
        cancelAnimationFrame(rafRef.current)
      }
    }
  }, [])

  const animateToAngle = (nextTarget: number) => {
    targetAngleRef.current = nextTarget
    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current)
    }

    const prefersReduced =
      typeof window !== 'undefined' &&
      window.matchMedia &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches

    if (prefersReduced) {
      currentAngleRef.current = nextTarget
      setDisplayAngle(nextTarget)
      return
    }

    const startAngle = currentAngleRef.current
    const deltaAngle = nextTarget - startAngle
    const duration = 760
    const startTime = performance.now()

    const step = (now: number) => {
      const elapsed = now - startTime
      const progress = Math.min(elapsed / duration, 1)
      const eased = easeInOutCubic(progress)
      const angle = startAngle + deltaAngle * eased
      currentAngleRef.current = angle
      setDisplayAngle(angle)

      if (progress < 1) {
        rafRef.current = requestAnimationFrame(step)
      } else {
        currentAngleRef.current = nextTarget
        setDisplayAngle(nextTarget)
        rafRef.current = null
      }
    }

    rafRef.current = requestAnimationFrame(step)
  }

  const handleSelectFeature = (targetIdx: number) => {
    if (targetIdx === activeIndex) return
    let stepDelta = (targetIdx - activeIndex + 3) % 3
    if (stepDelta === 2) stepDelta = -1
    const nextTargetAngle = targetAngleRef.current - stepDelta * 120

    setActiveIndex(targetIdx)
    setTilt({ rx: 0, ry: 0, px: 50, py: 35 })
    animateToAngle(nextTargetAngle)
  }

  const handleActivePointerMove = (e: React.MouseEvent<HTMLButtonElement>) => {
    const rect = e.currentTarget.getBoundingClientRect()
    const nx = (e.clientX - rect.left) / rect.width - 0.5
    const ny = (e.clientY - rect.top) / rect.height - 0.5
    setTilt({
      rx: Number((-ny * 4.5).toFixed(2)),
      ry: Number((nx * 5.5).toFixed(2)),
      px: Number((((e.clientX - rect.left) / rect.width) * 100).toFixed(1)),
      py: Number((((e.clientY - rect.top) / rect.height) * 100).toFixed(1)),
    })
  }

  const resetTilt = () => setTilt({ rx: 0, ry: 0, px: 50, py: 35 })

  return (
    <div className="relative w-full">
      {/* DESKTOP & TABLET: True 3D Circular Orbit with Direct Panel Selection */}
      <div
        className="hidden md:block relative w-full h-[510px] lg:h-[540px] select-none"
        style={{ perspective: '1500px', perspectiveOrigin: '50% 45%' }}
      >
        {/* Subtle Warm Champagne Central Aura */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 h-[380px] w-[380px] rounded-full blur-[115px] nocap-orb-glow"
          style={{
            background: 'radial-gradient(circle, rgba(200, 185, 154, 0.16) 0%, transparent 72%)',
          }}
        />

        {/* Tilted Orbital Ring Lines & Central Axis Marker */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 flex items-center justify-center"
          style={{ transform: 'perspective(1200px) rotateX(73deg) translateY(36px)' }}
        >
          <div
            className="rounded-full border border-[#C8B99A]/25 shadow-[0_0_50px_rgba(200,185,154,0.08)]"
            style={{ width: `${orbitRadiusX * 2.12}px`, height: `${orbitRadiusX * 2.12}px` }}
          />
          <div
            className="absolute rounded-full border border-dashed border-[#C8B99A]/25 nocap-spin-slow"
            style={{ width: `${orbitRadiusX * 1.62}px`, height: `${orbitRadiusX * 1.62}px` }}
          />
          <div className="absolute h-20 w-20 rounded-full border border-[#C8B99A]/35 flex items-center justify-center">
            <div className="h-2.5 w-2.5 rounded-full bg-[#C8B99A] shadow-[0_0_16px_rgba(200,185,154,0.85)]" />
          </div>
        </div>

        {/* Directly Clickable Orbiting Feature Panels */}
        {ORBIT_FEATURES.map((feat, idx) => {
          const thetaDeg = idx * 120 + displayAngle
          const thetaRad = (thetaDeg * Math.PI) / 180

          const x = Math.sin(thetaRad) * orbitRadiusX
          const z = Math.cos(thetaRad) * 140
          const y = (1 - Math.cos(thetaRad)) * -18 + 8
          const depth = (Math.cos(thetaRad) + 1) / 2 // 1 = front center, ~0.25 = rear flanks

          const scale = 0.78 + depth * 0.27
          const rotateY = -Math.sin(thetaRad) * 14
          const opacity = 0.68 + depth * 0.32
          const blurPx = (1 - depth) * 0.45
          const zIndex = Math.round(depth * 100) + 10
          const isActive = idx === activeIndex

          return (
            <button
              key={feat.num}
              type="button"
              onClick={() => handleSelectFeature(idx)}
              onMouseMove={isActive ? handleActivePointerMove : undefined}
              onMouseLeave={isActive ? resetTilt : undefined}
              aria-pressed={isActive}
              aria-label={`${feat.num} ${feat.heading}: ${feat.description}`}
              style={{
                position: 'absolute',
                left: '50%',
                top: '50%',
                zIndex,
                opacity,
                filter: blurPx > 0.05 ? `blur(${blurPx.toFixed(2)}px)` : 'none',
                transform: `translate3d(calc(-50% + ${x.toFixed(1)}px), calc(-50% + ${y.toFixed(1)}px), ${z.toFixed(
                  1,
                )}px) rotateY(${(rotateY + (isActive ? tilt.ry : 0)).toFixed(2)}deg) rotateX(${(isActive
                  ? tilt.rx
                  : 0
                ).toFixed(2)}deg) scale(${scale.toFixed(3)})`,
                transition:
                  'border-color 350ms ease, box-shadow 450ms ease, background-color 350ms ease',
              }}
              className={`group text-left w-[285px] lg:w-[355px] rounded-[28px] p-7 lg:p-8 overflow-hidden cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-[#C8B99A] ${
                isActive
                  ? 'bg-[#252525]/95 border border-[#C8B99A]/60 shadow-[0_32px_90px_rgba(0,0,0,0.82),0_0_45px_rgba(200,185,154,0.14)]'
                  : 'bg-[#1D1D1D]/92 border border-[#A9A39A]/25 hover:border-[#C8B99A]/60 hover:bg-[#252525]/90 shadow-[0_18px_45px_rgba(0,0,0,0.68)]'
              }`}
            >
              {/* Pointer-tracked sheen on active center panel */}
              {isActive && (
                <div
                  aria-hidden="true"
                  className="pointer-events-none absolute inset-0 transition-opacity duration-300"
                  style={{
                    background: `radial-gradient(280px circle at ${tilt.px}% ${tilt.py}%, rgba(200, 185, 154, 0.13), transparent 70%)`,
                  }}
                />
              )}

              {/* Top champagne precision edge */}
              <div
                aria-hidden="true"
                className={`pointer-events-none absolute inset-x-8 top-0 h-px bg-gradient-to-r from-transparent via-[#C8B99A]/75 to-transparent transition-opacity duration-500 ${
                  isActive ? 'opacity-100' : 'opacity-0 group-hover:opacity-70'
                }`}
              />

              {/* Oversized serif numeral depth layer */}
              <div
                aria-hidden="true"
                className={`pointer-events-none absolute -right-2 -top-4 font-serif font-bold text-[104px] leading-none select-none transition-colors duration-500 ${
                  isActive ? 'text-[#C8B99A]/[0.10]' : 'text-[#F3EFE7]/[0.05]'
                }`}
              >
                {feat.num}
              </div>

              <div className="relative z-10 flex flex-col justify-between min-h-[275px]">
                <div>
                  <div className="flex items-start justify-between gap-4 mb-7">
                    <div className="space-y-1.5">
                      <span
                        className={`inline-block font-mono text-[11px] uppercase tracking-[0.22em] transition-colors duration-300 ${
                          isActive ? 'text-[#C8B99A]' : 'text-[#A9A39A] group-hover:text-[#C8B99A]'
                        }`}
                      >
                        {feat.num} · {feat.codeLabel}
                      </span>
                      <div className="flex items-center gap-2">
                        <span
                          className={`h-1.5 w-1.5 rounded-full transition-colors ${
                            isActive ? 'bg-[#C8B99A]' : 'bg-[#A9A39A]/45 group-hover:bg-[#C8B99A]'
                          }`}
                        />
                        <span className="font-mono text-[10px] tracking-[0.16em] uppercase text-[#A9A39A]">
                          {isActive ? 'Active Focus' : 'Select Feature'}
                        </span>
                      </div>
                    </div>

                    <FeatureGeometricGlyph type={feat.visualType} active={isActive} />
                  </div>

                  <h3
                    className={`font-serif font-bold tracking-tight transition-colors duration-300 mb-3.5 ${
                      isActive
                        ? 'text-3xl lg:text-[2.15rem] text-[#F3EFE7]'
                        : 'text-2xl text-[#F3EFE7]/88 group-hover:text-[#F3EFE7]'
                    }`}
                  >
                    {feat.heading}
                  </h3>

                  <p
                    className={`text-sm lg:text-[15px] leading-relaxed transition-colors duration-300 ${
                      isActive ? 'text-[#F3EFE7]/92' : 'text-[#A9A39A] group-hover:text-[#F3EFE7]/80'
                    }`}
                  >
                    {feat.description}
                  </p>
                </div>

                <div className="mt-7 pt-4 border-t border-[#C8B99A]/15 flex items-center justify-between text-[11px] font-mono uppercase tracking-[0.18em]">
                  <span className={isActive ? 'text-[#C8B99A]' : 'text-[#A9A39A] group-hover:text-[#C8B99A]'}>
                    {feat.num} — {feat.heading}
                  </span>
                  <span
                    className={`transition-transform duration-300 ${
                      isActive
                        ? 'text-[#C8B99A]'
                        : 'text-[#A9A39A] group-hover:translate-x-0.5 group-hover:text-[#C8B99A]'
                    }`}
                  >
                    {isActive ? '●' : '→'}
                  </span>
                </div>
              </div>
            </button>
          )
        })}
      </div>

      {/* MOBILE: Direct Touch Circular Interaction */}
      <div className="md:hidden relative py-2">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 h-72 w-72 rounded-full border border-[#C8B99A]/15"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 h-52 w-52 rounded-full border border-dashed border-[#C8B99A]/25 nocap-spin-slow"
        />

        <div className="relative z-10 space-y-3">
          {ORBIT_FEATURES.map((feat, idx) => {
            const isActive = idx === activeIndex
            return (
              <button
                key={feat.num}
                type="button"
                onClick={() => handleSelectFeature(idx)}
                aria-pressed={isActive}
                className={`w-full text-left rounded-3xl border transition-all duration-500 overflow-hidden cursor-pointer ${
                  isActive
                    ? 'bg-[#252525] border-[#C8B99A]/60 p-6 shadow-[0_18px_45px_rgba(0,0,0,0.65)] scale-[1.01]'
                    : 'bg-[#1D1D1D]/85 border-[#A9A39A]/25 p-4 opacity-80 hover:opacity-100 hover:border-[#C8B99A]/45'
                }`}
              >
                <div className="flex items-center justify-between gap-3">
                  <div className="flex items-center gap-3">
                    <span
                      className={`font-mono text-xs tracking-[0.18em] ${
                        isActive ? 'text-[#C8B99A]' : 'text-[#A9A39A]'
                      }`}
                    >
                      {feat.num}
                    </span>
                    <h3
                      className={`font-serif font-bold tracking-tight ${
                        isActive ? 'text-2xl text-[#F3EFE7]' : 'text-lg text-[#F3EFE7]/85'
                      }`}
                    >
                      {feat.heading}
                    </h3>
                  </div>
                  <FeatureGeometricGlyph type={feat.visualType} active={isActive} />
                </div>

                <p
                  className={`mt-3 text-sm leading-relaxed transition-all duration-300 ${
                    isActive ? 'text-[#F3EFE7]/90' : 'text-[#A9A39A] line-clamp-2'
                  }`}
                >
                  {feat.description}
                </p>
              </button>
            )
          })}
        </div>
      </div>
    </div>
  )
}
