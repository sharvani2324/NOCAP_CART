import React, { useEffect, useRef, useState } from 'react'
import { BrandLogo } from '../components/BrandLogo'
import { CircularOrbitFeatures } from '../components/CircularOrbitFeatures'
import { useApp } from '../context/AppContext'

export const LandingPage: React.FC = () => {
  const { setView, health } = useApp()
  const pageRef = useRef<HTMLDivElement | null>(null)
  const [heroParallax, setHeroParallax] = useState({ x: 0, y: 0 })

  const verifiedSkuCount = (health?.catalogue_loaded ?? 5000).toLocaleString()

  useEffect(() => {
    const root = pageRef.current
    if (!root) return

    const targets = Array.from(root.querySelectorAll<HTMLElement>('.nocap-reveal'))
    if (targets.length === 0) return

    if (typeof IntersectionObserver === 'undefined') {
      targets.forEach((el) => el.classList.add('is-visible'))
      return
    }

    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add('is-visible')
            observer.unobserve(entry.target)
          }
        })
      },
      { threshold: 0.12, rootMargin: '0px 0px -30px 0px' },
    )

    targets.forEach((el) => observer.observe(el))
    return () => observer.disconnect()
  }, [])

  const pipelineSteps = [
    {
      num: '01',
      title: '1. Parse Constraints',
      body: 'Extracts English/Hinglish intent, budgets, brands, and 158 official attributes.',
    },
    {
      num: '02',
      title: '2. Retrieve & Filter',
      body: 'Applies deterministic SQL/Python filters over verified catalogue & policy records.',
    },
    {
      num: '03',
      title: '3. Answer / Clarify / Refuse',
      body: 'Clarifies ONLY when 2+ variants match and differ in what was asked; refuses gaps.',
    },
    {
      num: '04',
      title: '4. Audit Evidence',
      body: 'Verifies every stated price, SKU, and policy section before rendering the answer.',
    },
  ]

  const handleHeroMouseMove = (e: React.MouseEvent<HTMLElement>) => {
    const rect = e.currentTarget.getBoundingClientRect()
    const nx = (e.clientX - rect.left) / rect.width - 0.5
    const ny = (e.clientY - rect.top) / rect.height - 0.5
    setHeroParallax({
      x: Number((nx * 14).toFixed(1)),
      y: Number((ny * 14).toFixed(1)),
    })
  }

  return (
    <div
      ref={pageRef}
      className="relative min-h-screen w-full overflow-x-hidden bg-[#151515] text-[#F3EFE7] flex flex-col selection:bg-[#C8B99A]/30 selection:text-[#F3EFE7]"
    >
      {/* Subtle Architectural Background Depth (Zero Images, Restrained Minimalism) */}
      <div aria-hidden="true" className="pointer-events-none fixed inset-0 z-0 overflow-hidden">
        <div
          className="absolute -top-56 right-[10%] h-[540px] w-[540px] rounded-full blur-[150px] opacity-25"
          style={{
            background: 'radial-gradient(circle, rgba(200, 185, 154, 0.22) 0%, transparent 72%)',
          }}
        />
        <div
          className="absolute bottom-[-180px] -left-40 h-[480px] w-[480px] rounded-full blur-[150px] opacity-15"
          style={{
            background: 'radial-gradient(circle, rgba(200, 185, 154, 0.18) 0%, transparent 72%)',
          }}
        />
      </div>

      {/* Top Navigation */}
      <header className="sticky top-0 z-40 border-b border-[#C8B99A]/12 bg-[#151515]/85 backdrop-blur-xl">
        <div className="max-w-[1380px] mx-auto px-5 sm:px-10 h-16 sm:h-[78px] flex items-center justify-between gap-6">
          <div className="flex-shrink-0">
            <BrandLogo tone="champagne" />
          </div>

          <nav aria-label="Primary navigation" className="flex items-center gap-2 sm:gap-8">
            <button
              type="button"
              onClick={() => setView('chat')}
              className="group relative py-2 px-2 text-xs sm:text-sm font-medium text-[#A9A39A] hover:text-[#F3EFE7] transition-colors duration-300 whitespace-nowrap"
            >
              AI Assistant
              <span className="pointer-events-none absolute inset-x-2 bottom-0.5 h-px origin-left scale-x-0 bg-[#C8B99A] transition-transform duration-300 group-hover:scale-x-100" />
            </button>
            <button
              type="button"
              onClick={() => setView('discover')}
              className="group relative py-2 px-2 text-xs sm:text-sm font-medium text-[#A9A39A] hover:text-[#F3EFE7] transition-colors duration-300 whitespace-nowrap"
            >
              Discover Catalogue
              <span className="pointer-events-none absolute inset-x-2 bottom-0.5 h-px origin-left scale-x-0 bg-[#C8B99A] transition-transform duration-300 group-hover:scale-x-100" />
            </button>
            <button
              type="button"
              onClick={() => setView('compare')}
              className="group relative py-2 px-2 text-xs sm:text-sm font-medium text-[#A9A39A] hover:text-[#F3EFE7] transition-colors duration-300 whitespace-nowrap"
            >
              Compare
              <span className="pointer-events-none absolute inset-x-2 bottom-0.5 h-px origin-left scale-x-0 bg-[#C8B99A] transition-transform duration-300 group-hover:scale-x-100" />
            </button>
          </nav>
        </div>
      </header>

      {/* Main Content */}
      <main className="relative z-10 flex-1">
        {/* HERO SECTION — Pure Typography, Negative Space, Hairline Geometry */}
        <section
          onMouseMove={handleHeroMouseMove}
          onMouseLeave={() => setHeroParallax({ x: 0, y: 0 })}
          className="relative pt-14 sm:pt-20 lg:pt-24 pb-16 sm:pb-24 border-b border-[#C8B99A]/12"
        >
          <div className="max-w-[1380px] mx-auto px-5 sm:px-10 relative">
            {/* Hero Verification Pill */}
            <div className="nocap-enter flex flex-wrap items-center justify-between gap-4 mb-10 sm:mb-14">
              <div className="inline-flex flex-wrap items-center gap-3 px-4 py-2 rounded-full bg-[#252525]/85 border border-[#C8B99A]/25 text-[11px] font-mono uppercase tracking-[0.18em] text-[#F3EFE7]">
                <span className="h-1.5 w-1.5 rounded-full bg-[#C8B99A] shadow-[0_0_12px_rgba(200,185,154,0.8)]" />
                <span>NO CAP. NO GUESSING. ONLY VERIFIED SHOPPING.</span>
                <span className="hidden sm:inline text-[#A9A39A]/50">·</span>
                <span className="text-[#C8B99A] font-semibold">{verifiedSkuCount} Verified SKUs</span>
              </div>

              <span className="hidden lg:inline-block font-mono text-[11px] tracking-[0.26em] uppercase text-[#A9A39A]/70">
                NOCAP CART
              </span>
            </div>

            {/* Asymmetric Oversized Typography + Geometric CSS Reticle */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-center relative">
              <div className="lg:col-span-9 nocap-enter nocap-enter-delay-1 relative z-10">
                <h1 className="font-serif font-bold tracking-[-0.035em] leading-[0.93] text-[clamp(3rem,8vw,6.8rem)]">
                  <span className="block text-[#F3EFE7]">Shop Smarter.</span>
                  <span className="block text-[#C8B99A] sm:pl-10 lg:pl-20 mt-2">
                    Know What&apos;s True.
                  </span>
                </h1>
              </div>

              {/* Architectural Pure-CSS Orbital Emblem (Zero Photographs) */}
              <div
                aria-hidden="true"
                className="hidden lg:flex lg:col-span-3 items-center justify-end relative"
              >
                <div
                  style={{
                    transform: `translate3d(${heroParallax.x}px, ${heroParallax.y}px, 0)`,
                    transition: 'transform 450ms cubic-bezier(0.22, 1, 0.36, 1)',
                  }}
                  className="relative h-60 w-60 flex items-center justify-center"
                >
                  <div className="absolute inset-0 rounded-full border border-[#C8B99A]/18" />
                  <div className="absolute inset-4 rounded-full border border-dashed border-[#C8B99A]/30 nocap-spin-slow" />
                  <div className="absolute inset-11 rounded-full border border-[#A9A39A]/25 nocap-spin-reverse" />
                  <div className="absolute inset-x-0 h-px bg-gradient-to-r from-transparent via-[#C8B99A]/25 to-transparent" />
                  <div className="absolute inset-y-0 w-px bg-gradient-to-b from-transparent via-[#C8B99A]/25 to-transparent" />
                  <div className="relative h-16 w-16 rounded-full bg-[#252525] border border-[#C8B99A]/45 flex items-center justify-center shadow-[0_0_40px_rgba(200,185,154,0.12)]">
                    <span className="font-mono text-[10px] tracking-[0.22em] text-[#C8B99A]">00</span>
                  </div>
                </div>
              </div>
            </div>

            {/* Layered Hairline Split + Asymmetrical Description & CTAs */}
            <div className="mt-12 sm:mt-16 pt-8 sm:pt-10 border-t border-[#C8B99A]/15 grid grid-cols-1 lg:grid-cols-12 gap-8 items-start nocap-enter nocap-enter-delay-2">
              <div className="lg:col-span-5 flex items-center gap-3 text-[11px] font-mono uppercase tracking-[0.22em] text-[#A9A39A]">
                <span className="h-px w-8 bg-[#C8B99A]/50" />
                <span>NO CAP. JUST VERIFIED SHOPPING.</span>
              </div>

              <div className="lg:col-span-7 lg:pl-8 space-y-7">
                <p className="text-base sm:text-lg text-[#F3EFE7]/85 leading-relaxed max-w-2xl">
                  Discover products, compare verified specifications and make confident shopping decisions with an assistant that never guesses.
                </p>

                <div className="flex flex-wrap items-center gap-4">
                  <button
                    type="button"
                    onClick={() => setView('discover')}
                    className="group relative inline-flex items-center gap-3 px-7 py-3.5 rounded-full bg-[#C8B99A] hover:bg-[#F3EFE7] text-[#151515] font-semibold text-sm tracking-wide shadow-[0_12px_36px_rgba(200,185,154,0.18)] hover:shadow-[0_16px_42px_rgba(243,239,231,0.22)] transition-all duration-300 hover:-translate-y-0.5 active:translate-y-0"
                  >
                    <span>Start Shopping</span>
                    <svg
                      className="h-4 w-4 transition-transform duration-300 group-hover:translate-x-1"
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="2"
                    >
                      <path strokeLinecap="round" strokeLinejoin="round" d="M5 12h14m-6-6 6 6-6 6" />
                    </svg>
                  </button>

                  <button
                    type="button"
                    onClick={() => setView('chat')}
                    className="group inline-flex items-center gap-2.5 px-7 py-3.5 rounded-full bg-[#252525] hover:bg-[#2E2E2E] text-[#F3EFE7] border border-[#C8B99A]/30 hover:border-[#C8B99A]/80 font-medium text-sm tracking-wide transition-all duration-300 hover:-translate-y-0.5"
                  >
                    <span>Explore Assistant</span>
                    <span className="h-1.5 w-1.5 rounded-full bg-[#C8B99A] opacity-70 group-hover:opacity-100 transition-opacity" />
                  </button>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* THE THREE WOW FEATURES — Interactive 3D Circular Orbit Experience */}
        <section className="py-20 sm:py-28 relative overflow-hidden">
          <div className="max-w-[1380px] mx-auto px-5 sm:px-10">
            <div className="nocap-reveal mb-8 sm:mb-10 flex flex-wrap items-end justify-between gap-4 border-b border-[#C8B99A]/12 pb-6">
              <div className="flex items-center gap-3 font-mono text-[11px] uppercase tracking-[0.24em] text-[#C8B99A]">
                <span className="h-1.5 w-1.5 rounded-full bg-[#C8B99A]" />
                <span>01 · 02 · 03</span>
              </div>
              <span className="font-mono text-[11px] uppercase tracking-[0.2em] text-[#A9A39A]">
                DISCOVER · VERIFY · TRUST
              </span>
            </div>

            <div className="nocap-reveal">
              <CircularOrbitFeatures />
            </div>
          </div>
        </section>

        {/* HOW IT WORKS — Layered Architectural Stepped Rail */}
        <section className="py-20 sm:py-28 border-t border-[#C8B99A]/12 bg-[#181818]">
          <div className="max-w-[1380px] mx-auto px-5 sm:px-10">
            {/* Section Header */}
            <div className="nocap-reveal flex flex-col lg:flex-row lg:items-end justify-between gap-6 mb-14 sm:mb-16">
              <div>
                <div className="font-mono text-[11px] uppercase tracking-[0.24em] text-[#C8B99A] mb-3.5 flex items-center gap-3">
                  <span className="h-px w-6 bg-[#C8B99A]/60" />
                  <span>HOW IT WORKS</span>
                </div>
                <h2 className="font-serif text-3xl sm:text-5xl lg:text-[3.25rem] font-bold tracking-tight text-[#F3EFE7] leading-[1.05]">
                  Grounded Verification Pipeline
                </h2>
              </div>

              <div className="inline-flex items-center gap-2.5 self-start lg:self-auto px-4 py-2 rounded-full bg-[#252525] border border-[#C8B99A]/35 text-xs font-medium text-[#F3EFE7] shadow-[0_0_28px_rgba(200,185,154,0.08)]">
                <span className="h-1.5 w-1.5 rounded-full bg-[#C8B99A]" />
                <span>Zero Price Hallucination Guarantee</span>
              </div>
            </div>

            {/* Modular Asymmetric Stepped Grid */}
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 border-t border-[#C8B99A]/15">
              {pipelineSteps.map((step, idx) => (
                <article
                  key={step.num}
                  style={{ transitionDelay: `${idx * 90}ms` }}
                  className="nocap-reveal group relative p-7 sm:p-8 border-b border-[#C8B99A]/15 md:border-r md:last:border-r-0 lg:border-b-0 hover:bg-[#252525]/70 transition-all duration-300"
                >
                  {/* Top champagne indicator expanding on hover */}
                  <div
                    aria-hidden="true"
                    className="pointer-events-none absolute top-0 left-0 right-0 h-[1.5px] bg-[#C8B99A] origin-left scale-x-0 group-hover:scale-x-100 transition-transform duration-500"
                  />

                  {/* Layered Oversized Typographic Index */}
                  <div className="flex items-start justify-between gap-3 mb-10">
                    <span className="font-serif text-5xl sm:text-6xl font-bold leading-none text-[#C8B99A]/25 group-hover:text-[#C8B99A]/55 transition-colors duration-300 select-none">
                      {step.num}
                    </span>
                    <span className="h-2 w-2 rounded-full border border-[#C8B99A]/50 group-hover:bg-[#C8B99A] transition-colors duration-300 mt-2" />
                  </div>

                  <h3 className="font-serif text-xl font-semibold text-[#F3EFE7] mb-3 group-hover:text-[#C8B99A] transition-colors duration-300">
                    {step.title}
                  </h3>

                  <p className="text-sm leading-relaxed text-[#A9A39A] group-hover:text-[#F3EFE7]/85 transition-colors duration-300">
                    {step.body}
                  </p>
                </article>
              ))}
            </div>
          </div>
        </section>
      </main>

      {/* Preserved Footer */}
      <footer className="relative z-10 border-t border-[#C8B99A]/15 bg-[#151515] py-8">
        <div className="max-w-[1380px] mx-auto px-5 sm:px-10 flex flex-col sm:flex-row items-center justify-between gap-3 text-xs text-[#A9A39A]">
          <span className="text-[#F3EFE7] font-medium">
            NOCAP CART · No Cap. Just Verified Shopping.
          </span>
          <span className="text-center sm:text-right">
            Grounded over Saffron Retail Group R3 Catalogue &amp; Store Policy · Snapshot 1 Oct 2026
          </span>
        </div>
      </footer>
    </div>
  )
}
