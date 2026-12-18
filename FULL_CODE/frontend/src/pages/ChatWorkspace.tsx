import React, { useEffect, useRef, useState } from 'react'
import { Compass, FileCheck2, GitCompare, Loader2, RotateCcw, Send, Sparkles } from 'lucide-react'
import { EvidencePanel } from '../components/EvidencePanel'
import { TrustBadge } from '../components/TrustBadge'
import { VoiceInputButton } from '../components/VoiceInputButton'
import { useApp } from '../context/AppContext'
import { ProductCard } from '../products/ProductCard'

const CHAT_SUGGESTIONS = [
  'Show me cotton curtains under ₹1,000',
  'Products with Bluetooth',
  'Headphones with long battery life',
  'Compare two available kettles',
  'Kitne ke order pe free delivery milti hai?',
  'Can I return something if I don’t like it?',
]

export const ChatWorkspace: React.FC = () => {
  const {
    messages,
    convState,
    chatLoading,
    chatError,
    submitChatQuery,
    startNewChat,
    compareList,
    setView,
    aiNavigationEnabled,
    navVoiceState,
    navVoiceStatusText,
    navVoiceLang,
    navVoiceTranscript,
    navVoiceFeedback,
    navVoiceError,
    toggleAiNavigation,
    retryAiNavigationVoice,
    setAiNavigationOff,
    toggleNavVoiceLang,
  } = useApp()
  const [input, setInput] = useState('')
  const bottomRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, chatLoading])

  const handleSend = (e: React.FormEvent) => {
    e.preventDefault()
    if (!input.trim() || chatLoading) return
    const q = input
    setInput('')
    submitChatQuery(q)
  }

  return (
    <div className="flex flex-col h-screen bg-[#151515]">
      {/* Top Bar */}
      <header className="px-6 py-3.5 border-b border-[#C8B99A]/15 bg-[#252525] flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-bold text-[#F3EFE7] flex items-center gap-2">
            <Sparkles className="w-4 h-4 text-[#C8B99A]" />
            NOCAP CART Assistant
          </h1>
          <div className="text-xs text-[#A9A39A]">
            One unified assistant for verified products, specifications, prices, and official store policies
          </div>
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          {convState?.active_sub_category && (
            <span className="text-xs px-2.5 py-1 rounded-full bg-[#151515] border border-[#C8B99A]/25 text-[#C8B99A] font-medium">
              Category: {convState.active_sub_category.replace(/\|/g, ', ')}
            </span>
          )}
          {convState?.budget_max && (
            <span className="text-xs px-2.5 py-1 rounded-full bg-[#151515] border border-[#C8B99A]/40 text-[#C8B99A] font-mono">
              ≤ ₹{convState.budget_max.toLocaleString('en-IN')}
            </span>
          )}
          {convState?.active_product_ids && convState.active_product_ids.length > 0 && !convState?.selected_product_id && (
            <span className="text-xs px-2.5 py-1 rounded-full bg-[#151515] border border-[#C8B99A]/20 text-[#A9A39A] font-mono">
              Context: {convState.active_product_ids.length} SKUs
            </span>
          )}
          {convState?.selected_product_id && (() => {
            const matchedSelected = [...messages]
              .reverse()
              .flatMap((m) => m.response?.products || [])
              .find((p) => p.product_id === convState.selected_product_id)
            return (
              <span
                title={matchedSelected?.title || convState.selected_product_id}
                className="text-xs px-2.5 py-1 rounded-full bg-[#C8B99A] text-[#151515] font-semibold max-w-xs truncate"
              >
                Selected: {matchedSelected ? `${matchedSelected.title} (${convState.selected_product_id})` : convState.selected_product_id}
              </span>
            )
          })()}
          {compareList.length >= 2 && (
            <button
              type="button"
              onClick={() => setView('compare')}
              className="text-xs px-3 py-1.5 rounded-xl bg-[#C8B99A] hover:bg-[#F3EFE7] text-[#151515] font-semibold inline-flex items-center gap-1 transition-colors"
            >
              <GitCompare className="w-3.5 h-3.5" />
              Compare ({compareList.length})
            </button>
          )}
          <button
            type="button"
            onClick={toggleAiNavigation}
            aria-pressed={navVoiceState === 'LISTENING' || navVoiceState === 'PROCESSING'}
            title={
              navVoiceState === 'LISTENING'
                ? 'Listening for voice navigation commands — click to stop'
                : navVoiceState === 'INITIALIZING'
                  ? 'Initializing microphone...'
                  : navVoiceState === 'ERROR'
                    ? 'Microphone error — check notice below'
                    : 'Activate AI Navigation inside this AI Assistant'
            }
            className={`text-xs px-3 py-1.5 rounded-xl border font-semibold inline-flex items-center gap-1.5 transition-colors ${
              navVoiceState === 'LISTENING' || navVoiceState === 'PROCESSING'
                ? 'bg-[#C8B99A] text-[#151515] border-[#C8B99A] shadow-sm shadow-[#C8B99A]/25'
                : navVoiceState === 'ERROR'
                  ? 'bg-[#151515] border-red-400/55 text-red-200 hover:border-red-400'
                  : 'bg-[#151515] border-[#C8B99A]/35 text-[#C8B99A] hover:border-[#C8B99A] hover:text-[#F3EFE7]'
            }`}
          >
            {navVoiceState === 'INITIALIZING' || navVoiceState === 'PROCESSING' ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <Compass className="w-3.5 h-3.5" />
            )}
            <span>
              {navVoiceState === 'INITIALIZING'
                ? 'Initializing...'
                : navVoiceState === 'LISTENING'
                  ? 'AI Navigation · Listening'
                  : navVoiceState === 'PROCESSING'
                    ? 'AI Navigation · Executing'
                    : navVoiceState === 'ERROR'
                      ? 'AI Navigation · Mic Error'
                      : 'AI Navigation'}
            </span>
            <span
              className={`w-1.5 h-1.5 rounded-full ${
                navVoiceState === 'LISTENING'
                  ? 'bg-[#151515] animate-ping'
                  : navVoiceState === 'ERROR'
                    ? 'bg-red-400'
                    : 'bg-[#A9A39A]/60'
              }`}
            />
          </button>
          <button
            type="button"
            onClick={startNewChat}
            className="text-xs px-3 py-1.5 rounded-xl bg-[#151515] border border-[#C8B99A]/25 text-[#C8B99A] hover:border-[#C8B99A] hover:text-[#F3EFE7] inline-flex items-center gap-1 transition-colors"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            Reset
          </button>
        </div>
      </header>

      {/* Messages Feed */}
      <div className="flex-1 overflow-y-auto px-4 sm:px-6 py-6 space-y-5">
        <div className="max-w-4xl mx-auto space-y-5">
          {messages.map((m) => {
            if (m.role === 'user') {
              return (
                <div key={m.id} className="flex justify-end">
                  <div className="max-w-[80%] rounded-2xl rounded-br-sm px-4 py-3 bg-[#C8B99A] text-[#151515] font-medium text-sm shadow-md shadow-black/35">
                    {m.text}
                  </div>
                </div>
              )
            }

            const resp = m.response
            const kind = resp?.question_kind || resp?.evidence?.question_kind || 'product'
            const hasPolicy = Boolean(resp && resp.cited_policy_sections.length > 0)

            return (
              <div key={m.id} className="flex justify-start">
                <div className="w-full max-w-[92%] rounded-2xl rounded-bl-sm px-5 py-4 bg-[#252525] border border-[#C8B99A]/15 shadow-md shadow-black/30">
                  {resp && (
                    <div className="flex flex-wrap items-center gap-2 mb-2.5">
                      <TrustBadge label={resp.evidence.trust_label} />
                      {kind === 'mixed' && resp.action === 'answer' && (
                        <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-semibold bg-[#151515] text-[#C8B99A] border border-[#C8B99A]/25">
                          <FileCheck2 className="w-3.5 h-3.5 text-[#C8B99A]" />
                          Product + Policy
                        </span>
                      )}
                    </div>
                  )}

                  <div className="text-sm text-[#F3EFE7] whitespace-pre-line leading-relaxed">{m.text}</div>

                  {/* Compact Policy Citation Strip */}
                  {hasPolicy && resp && (
                    <div className="mt-3 flex flex-wrap items-center gap-1.5 text-xs">
                      <span className="font-semibold text-[#A9A39A]">Policy citation:</span>
                      {resp.cited_policy_sections.map((sec) => (
                        <span
                          key={sec}
                          className="font-mono font-semibold text-[11px] px-2 py-0.5 rounded-md bg-[#C8B99A] text-[#151515]"
                        >
                          §{sec}
                        </span>
                      ))}
                    </div>
                  )}

                  {/* Clarification Interactive Selector */}
                  {resp && resp.action === 'clarify' && resp.clarification_options.length > 0 && (
                    <div className="mt-4 p-3.5 rounded-xl bg-[#151515] border border-[#C8B99A]/45 space-y-2.5">
                      <div className="text-xs font-semibold text-[#F3EFE7]">
                        Select the exact matching product or variant you mean:
                      </div>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                        {resp.clarification_options.map((opt) => (
                          <button
                            key={opt.product_id}
                            type="button"
                            onClick={() =>
                              submitChatQuery(`${opt.title} (${opt.product_id})`, {
                                selectedProductId: opt.product_id,
                              })
                            }
                            className="text-left p-2.5 rounded-xl bg-[#252525] hover:border-[#C8B99A] border border-[#C8B99A]/25 transition-colors"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-mono text-[11px] font-semibold text-[#C8B99A]">
                                {opt.product_id}
                              </span>
                              <span className="text-xs font-bold text-[#F3EFE7]">
                                ₹{opt.price_inr.toLocaleString('en-IN')}
                              </span>
                            </div>
                            <div className="text-xs font-semibold text-[#F3EFE7] mt-0.5 line-clamp-1">
                              {opt.title}
                            </div>
                            <div className="text-[11px] text-[#C8B99A] mt-0.5">{opt.key_diff}</div>
                          </button>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Verified Product Cards */}
                  {resp && resp.products && resp.products.length > 0 && (
                    <div className="mt-4 grid grid-cols-1 md:grid-cols-2 gap-3">
                      {resp.products.slice(0, 6).map((prod, idx) => (
                        <ProductCard key={prod.product_id || `chat-prod-${idx}`} product={prod} compact />
                      ))}
                    </div>
                  )}

                  {/* Collapsible Verified Sources */}
                  {resp && (
                    <EvidencePanel
                      evidence={resp.evidence}
                      citedProductIds={resp.cited_product_ids}
                      citedPolicySections={resp.cited_policy_sections}
                      latencyMs={resp.latency_ms}
                      tokensIn={resp.tokens_in}
                      tokensOut={resp.tokens_out}
                    />
                  )}
                </div>
              </div>
            )
          })}

          {chatLoading && (
            <div className="flex justify-start">
              <div className="px-4 py-3 rounded-2xl bg-[#252525] border border-[#C8B99A]/20 text-xs font-medium text-[#C8B99A] flex items-center gap-2">
                <Loader2 className="w-4 h-4 animate-spin text-[#C8B99A]" />
                Verifying catalogue &amp; policy evidence...
              </div>
            </div>
          )}

          {chatError && (
            <div className="p-3.5 rounded-xl bg-[#252525] border border-[#C8B99A]/60 text-xs text-[#F3EFE7]">
              Backend Error: {chatError}
            </div>
          )}

          <div ref={bottomRef} />
        </div>
      </div>

      {/* Suggested Queries & Composer */}
      <div className="border-t border-[#C8B99A]/15 bg-[#252525] px-4 sm:px-6 py-3.5">
        <div className="max-w-4xl mx-auto space-y-2.5">
          {(aiNavigationEnabled || navVoiceState !== 'IDLE') && (
            <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 rounded-xl bg-[#151515] border border-[#C8B99A]/35 text-[11px] text-[#C8B99A]">
              <div className="flex items-center gap-2 min-w-0 flex-1">
                {navVoiceState === 'INITIALIZING' || navVoiceState === 'PROCESSING' ? (
                  <Loader2 className="w-3.5 h-3.5 shrink-0 animate-spin text-[#C8B99A]" />
                ) : (
                  <Compass className={`w-3.5 h-3.5 shrink-0 ${navVoiceState === 'LISTENING' ? 'animate-pulse text-[#C8B99A]' : navVoiceState === 'ERROR' ? 'text-red-300' : ''}`} />
                )}
                <div className="min-w-0">
                  <span className="font-semibold text-[#F3EFE7] mr-1.5">
                    {navVoiceStatusText ||
                      (navVoiceState === 'LISTENING'
                        ? 'Listening...'
                        : navVoiceState === 'INITIALIZING'
                          ? 'Initializing microphone...'
                          : navVoiceState === 'PROCESSING'
                            ? 'Processing your command...'
                            : navVoiceState === 'ERROR'
                              ? 'Microphone Error'
                              : 'AI Navigation')}
                  </span>
                  {navVoiceError ? (
                    <span className="text-red-300">{navVoiceError}</span>
                  ) : navVoiceTranscript ? (
                    <span className="text-[#C8B99A] truncate">Heard: &ldquo;{navVoiceTranscript}&rdquo;</span>
                  ) : navVoiceFeedback ? (
                    <span className="text-[#A9A39A]">{navVoiceFeedback}</span>
                  ) : null}
                </div>
              </div>
              <div className="flex items-center gap-1.5 shrink-0">
                {navVoiceState === 'ERROR' && (
                  <button
                    type="button"
                    onClick={retryAiNavigationVoice}
                    className="px-2 py-0.5 rounded-md bg-[#C8B99A] hover:bg-[#F3EFE7] text-[10px] font-semibold text-[#151515]"
                  >
                    Retry
                  </button>
                )}
                <button
                  type="button"
                  onClick={toggleNavVoiceLang}
                  className="px-2 py-0.5 rounded-md bg-[#252525] border border-[#C8B99A]/25 text-[10px] font-mono text-[#C8B99A] hover:border-[#C8B99A]"
                  title="Switch AI Navigation voice language"
                >
                  {navVoiceLang === 'hi-IN' ? 'HI/EN' : 'EN'}
                </button>
                <button
                  type="button"
                  onClick={setAiNavigationOff}
                  className="px-2 py-0.5 rounded-md bg-[#252525] border border-[#C8B99A]/30 text-[10px] font-semibold text-[#F3EFE7] hover:border-[#C8B99A]"
                >
                  Turn Off
                </button>
              </div>
            </div>
          )}
          <div className="flex flex-wrap gap-1.5">
            {CHAT_SUGGESTIONS.map((sq) => (
              <button
                key={sq}
                type="button"
                onClick={() => submitChatQuery(sq)}
                disabled={chatLoading}
                className="px-2.5 py-1 rounded-full text-[11px] font-medium bg-[#151515] hover:border-[#C8B99A] hover:text-[#F3EFE7] text-[#C8B99A] border border-[#C8B99A]/20 transition-colors"
              >
                {sq}
              </button>
            ))}
          </div>

          <form onSubmit={handleSend} className="flex items-center gap-2">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask naturally in English, Hindi, or Hinglish — products, specs, comparisons, or policies..."
              className="flex-1 px-4 py-3 rounded-xl bg-[#151515] border border-[#C8B99A]/25 focus:border-[#C8B99A] focus:outline-none text-sm text-[#F3EFE7] placeholder-[#A9A39A]"
            />
            <VoiceInputButton
              onTranscript={(t) => {
                if (aiNavigationEnabled) {
                  setInput('')
                  void submitChatQuery(t)
                } else {
                  setInput((prev) => (prev ? `${prev} ${t}` : t))
                }
              }}
            />
            <button
              type="submit"
              disabled={chatLoading || !input.trim()}
              className="px-5 py-3 rounded-xl bg-[#C8B99A] hover:bg-[#F3EFE7] disabled:opacity-50 text-[#151515] text-sm font-semibold inline-flex items-center gap-1.5 transition-colors"
            >
              <Send className="w-4 h-4" />
              Send
            </button>
          </form>
        </div>
      </div>
    </div>
  )
}
