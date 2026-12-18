import React from 'react'
import { AlertCircle, CheckCircle2, FileCheck2, HelpCircle } from 'lucide-react'
import type { TrustLabel } from '../types'

export const TrustBadge: React.FC<{ label: TrustLabel }> = ({ label }) => {
  if (label === 'Catalogue Verified') {
    return (
      <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-[#C8B99A]/15 text-[#F3EFE7] border border-[#C8B99A]/35">
        <CheckCircle2 className="w-3.5 h-3.5 text-[#C8B99A]" />
        Catalogue Verified
      </span>
    )
  }
  if (label === 'Policy Verified') {
    return (
      <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-[#C8B99A]/15 text-[#F3EFE7] border border-[#C8B99A]/35">
        <FileCheck2 className="w-3.5 h-3.5 text-[#C8B99A]" />
        Policy Verified
      </span>
    )
  }
  if (label === 'Needs Clarification') {
    return (
      <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-[#151515] text-[#C8B99A] border border-[#C8B99A]/50">
        <HelpCircle className="w-3.5 h-3.5 text-[#C8B99A]" />
        Needs Clarification
      </span>
    )
  }
  return (
    <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-[#151515] text-[#C8B99A] border border-[#C8B99A]/50">
      <AlertCircle className="w-3.5 h-3.5 text-[#C8B99A]" />
      Information Unavailable
    </span>
  )
}
