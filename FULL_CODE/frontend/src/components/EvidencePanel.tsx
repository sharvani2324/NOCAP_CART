import React, { useState } from 'react'
import { ChevronDown, ChevronUp, ShieldCheck } from 'lucide-react'
import type { EvidenceBundle } from '../types'

export const EvidencePanel: React.FC<{
  evidence: EvidenceBundle
  citedProductIds: string[]
  citedPolicySections: string[]
  latencyMs?: number
  tokensIn?: number
  tokensOut?: number
}> = ({ evidence, citedProductIds, citedPolicySections, latencyMs, tokensIn, tokensOut }) => {
  const [open, setOpen] = useState(false)

  const summaryBits: string[] = []
  if (citedProductIds.length > 0) {
    summaryBits.push(`${citedProductIds.length} SKU${citedProductIds.length === 1 ? '' : 's'}`)
  }
  if (citedPolicySections.length > 0) {
    summaryBits.push(citedPolicySections.map((s) => `§${s}`).join(', '))
  }

  return (
    <div className="mt-3 rounded-xl border border-[#C8B99A]/20 bg-[#151515]/85 overflow-hidden">
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        className="w-full px-3.5 py-2 flex items-center justify-between text-xs font-semibold text-[#F3EFE7] hover:bg-[#C8B99A]/10 transition-colors"
      >
        <span className="flex items-center gap-1.5 flex-wrap">
          <ShieldCheck className="w-3.5 h-3.5 text-[#C8B99A]" />
          Verified Sources
          {evidence.evidence_status && (
            <span
              className={`font-mono text-[10px] uppercase px-2 py-0.5 rounded-full border ${
                evidence.evidence_status === 'verified'
                  ? 'bg-[#C8B99A]/15 text-[#C8B99A] border-[#C8B99A]/35'
                  : 'bg-[#252525] text-[#F3EFE7] border-[#C8B99A]/45'
              }`}
            >
              {evidence.evidence_status.replace(/_/g, ' ')}
            </span>
          )}
          {summaryBits.length > 0 && (
            <span className="font-mono text-[11px] font-medium px-2 py-0.5 rounded-full bg-[#C8B99A]/15 text-[#C8B99A]">
              {summaryBits.join(' · ')}
            </span>
          )}
          {latencyMs !== undefined && (
            <span className="font-mono text-[11px] font-normal text-[#A9A39A]">
              {latencyMs.toFixed(1)} ms · {tokensIn ?? 0}/{tokensOut ?? 0} tok
            </span>
          )}
        </span>
        {open ? <ChevronUp className="w-4 h-4 text-[#A9A39A]" /> : <ChevronDown className="w-4 h-4 text-[#A9A39A]" />}
      </button>

      {open && (
        <div className="px-3.5 pb-3.5 pt-2.5 border-t border-[#C8B99A]/15 space-y-2.5 text-xs text-[#F3EFE7]">
          <div className="text-[#C8B99A]/90">{evidence.verification_status}</div>

          {evidence.evidence_findings && (
            <div className="p-2.5 rounded-lg bg-[#252525] border border-[#C8B99A]/15 space-y-1.5 text-[11px]">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold text-[#C8B99A]">
                  Catalogue Investigation ({evidence.evidence_findings.evidence_status.replace(/_/g, ' ').toUpperCase()})
                </span>
                <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-[#151515] border border-[#C8B99A]/25 text-[#C8B99A]">
                  {evidence.evidence_findings.product_id?.trim() || 'Not specified in catalogue'}
                </span>
              </div>
              <div className="text-[#A9A39A]">
                Fields inspected: {evidence.evidence_findings.fields_searched.join(', ')}
              </div>
              {evidence.evidence_findings.verified_evidence.map((ve, i) => (
                <div key={i} className="text-[#F3EFE7]">
                  • {ve}
                </div>
              ))}
              {evidence.evidence_findings.related_clues.map((rc, i) => (
                <div key={i} className="text-[#C8B99A]">
                  • {rc}
                </div>
              ))}
              {evidence.evidence_findings.unavailable_details.map((ud, i) => (
                <div key={i} className="text-[#A9A39A] italic">
                  • {ud}
                </div>
              ))}
            </div>
          )}

          {evidence.detected_topics && evidence.detected_topics.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="font-semibold text-[#A9A39A]">Detected:</span>
              {evidence.detected_topics.map((t) => (
                <span
                  key={t}
                  className="px-2 py-0.5 rounded-full bg-[#252525] text-[#C8B99A] border border-[#C8B99A]/35 text-[11px] font-medium"
                >
                  {t}
                </span>
              ))}
            </div>
          )}

          {citedProductIds.length > 0 && (
            <div className="space-y-1.5">
              <div>
                <span className="font-semibold text-[#F3EFE7]">Catalogue SKUs: </span>
                <span className="inline-flex flex-wrap gap-1 mt-1">
                  {citedProductIds.map((pid) => (
                    <span
                      key={pid}
                      className="font-mono px-1.5 py-0.5 rounded bg-[#252525] border border-[#C8B99A]/25 text-[#C8B99A] text-[11px]"
                    >
                      {pid}
                    </span>
                  ))}
                </span>
              </div>
              {evidence.cited_products && evidence.cited_products.length > 0 && (
                <div className="space-y-1">
                  {evidence.cited_products.map((cp, idx) => (
                    <div
                      key={cp.product_id || `cited-${idx}`}
                      className="flex flex-wrap items-center gap-2 text-[11px] bg-[#252525] border border-[#C8B99A]/15 px-2.5 py-1 rounded"
                    >
                      <span className="font-mono text-[#C8B99A] font-semibold">
                        {cp.product_id?.trim() || 'Not specified in catalogue'}
                      </span>
                      <span className="text-[#F3EFE7]/90 truncate">{cp.title}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {evidence.stated_facts && evidence.stated_facts.length > 0 && (
            <div>
              <div className="font-semibold mb-1 text-[#F3EFE7]">Verified Catalogue Facts:</div>
              <div className="space-y-1">
                {evidence.stated_facts.map((sf, idx) => (
                  <div
                    key={`${sf.product_id}-${sf.field}-${idx}`}
                    className="font-mono text-[11px] bg-[#252525] border border-[#C8B99A]/15 text-[#C8B99A] px-2 py-1 rounded"
                  >
                    {sf.product_id}.{sf.field} = {JSON.stringify(sf.value)}
                  </div>
                ))}
              </div>
            </div>
          )}

          {citedPolicySections.length > 0 && (
            <div>
              <span className="font-semibold text-[#F3EFE7]">Official Policy Sections: </span>
              <span className="inline-flex flex-wrap gap-1 mt-1">
                {citedPolicySections.map((sec) => (
                  <span
                    key={sec}
                    className="font-mono font-semibold px-1.5 py-0.5 rounded bg-[#C8B99A] text-[#151515] text-[11px]"
                  >
                    §{sec}
                  </span>
                ))}
              </span>
            </div>
          )}

          {evidence.policy_records && evidence.policy_records.length > 0 && (
            <div className="space-y-1.5">
              <div className="font-semibold text-[#F3EFE7]">Official Policy Wording:</div>
              {evidence.policy_records.map((pr) => (
                <div
                  key={pr.section_id}
                  className="p-2.5 rounded-lg bg-[#252525] border border-[#C8B99A]/20 text-[11px] leading-relaxed"
                >
                  <div className="font-semibold text-[#C8B99A]">
                    §{pr.section_id} — {pr.subsection_name || pr.section_name}
                  </div>
                  <div className="mt-0.5 text-[#F3EFE7]/85">{pr.official_text || pr.content}</div>
                </div>
              ))}
            </div>
          )}

          {evidence.notes && evidence.notes.length > 0 && (
            <div className="text-[11px] text-[#A9A39A] italic">
              Engine trace: {evidence.notes.join(' | ')}
            </div>
          )}
        </div>
      )}
    </div>
  )
}
