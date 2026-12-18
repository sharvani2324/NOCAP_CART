import React, { useEffect, useRef, useState } from 'react'
import { Mic, MicOff } from 'lucide-react'

interface Props {
  onTranscript: (text: string) => void
  onListeningChange?: (listening: boolean) => void
  ariaLabel?: string
  className?: string
}

export type VoiceLocale = 'en-IN' | 'hi-IN'

interface SpeechRecAlternative {
  transcript: string
}

interface SpeechRecResult {
  0: SpeechRecAlternative
}

interface SpeechRecEvent {
  results: ArrayLike<SpeechRecResult>
}

interface SpeechRecErrorEvent {
  error?: string
}

interface SpeechRecInstance {
  lang: string
  interimResults: boolean
  maxAlternatives: number
  onresult: ((e: SpeechRecEvent) => void) | null
  onerror: ((e: SpeechRecErrorEvent) => void) | null
  onend: (() => void) | null
  start: () => void
  stop: () => void
}

function getSpeechRecognition(): (new () => SpeechRecInstance) | null {
  if (typeof window === 'undefined') return null
  const w = window as unknown as Record<string, unknown>
  return (w.SpeechRecognition || w.webkitSpeechRecognition || null) as
    | (new () => SpeechRecInstance)
    | null
}

/**
 * Original microphone component: pure voice transcription into the existing input box
 * supporting English (en-IN) and Hindi/Hinglish (hi-IN), with zero connection to AI Navigation.
 */
export const VoiceInputButton: React.FC<Props> = ({
  onTranscript,
  onListeningChange,
  ariaLabel = 'Voice search input',
  className = '',
}) => {
  const [listening, setListening] = useState(false)
  const [voiceLang, setVoiceLang] = useState<VoiceLocale>('en-IN')
  const [hint, setHint] = useState<string | null>(null)
  const recRef = useRef<SpeechRecInstance | null>(null)
  const hintTimerRef = useRef<number | null>(null)
  const supported = getSpeechRecognition() !== null

  const updateListening = (next: boolean) => {
    setListening(next)
    onListeningChange?.(next)
  }

  const showHint = (message: string) => {
    setHint(message)
    if (hintTimerRef.current !== null) {
      window.clearTimeout(hintTimerRef.current)
    }
    hintTimerRef.current = window.setTimeout(() => setHint(null), 4000)
  }

  useEffect(() => {
    const stopListener = (ev: Event) => {
      const detail = (ev as CustomEvent<{ source?: string }>).detail
      if (detail?.source === 'ai-navigation' && recRef.current) {
        try {
          recRef.current.stop()
        } catch {
          // ignore
        }
        recRef.current = null
        setListening(false)
        onListeningChange?.(false)
      }
    }
    window.addEventListener('nocap:stop-mic-source', stopListener)
    return () => {
      window.removeEventListener('nocap:stop-mic-source', stopListener)
      if (hintTimerRef.current !== null) {
        window.clearTimeout(hintTimerRef.current)
      }
      if (recRef.current) {
        try {
          recRef.current.stop()
        } catch {
          // ignore cleanup failure
        }
      }
    }
  }, [onListeningChange])

  if (!supported) {
    return (
      <button
        type="button"
        disabled
        title="Voice input is available in Chrome or Edge."
        className={`p-2.5 rounded-xl border border-[#C8B99A]/15 bg-[#151515] text-[#A9A39A]/50 cursor-not-allowed ${className}`}
      >
        <Mic className="w-4 h-4" />
      </button>
    )
  }

  const handleToggleLocale = () => {
    setVoiceLang((prev) => (prev === 'en-IN' ? 'hi-IN' : 'en-IN'))
  }

  const handleToggle = () => {
    const Ctor = getSpeechRecognition()
    if (!Ctor) return

    if (listening && recRef.current) {
      try {
        recRef.current.stop()
      } catch {
        // ignore stop failure
      }
      updateListening(false)
      recRef.current = null
      return
    }

    // Ensure navigation mic stops if open so browser mic doesn't conflict, without sharing state
    window.dispatchEvent(new CustomEvent('nocap:stop-mic-source', { detail: { source: 'original-mic' } }))

    const rec = new Ctor()
    rec.lang = voiceLang
    rec.interimResults = false
    rec.maxAlternatives = 1
    recRef.current = rec
    setHint(null)
    updateListening(true)

    rec.onresult = (event) => {
      const transcript = event.results?.[0]?.[0]?.transcript?.trim()
      if (transcript) {
        onTranscript(transcript)
      }
    }
    rec.onerror = (event) => {
      updateListening(false)
      recRef.current = null
      const code = event?.error
      if (code === 'not-allowed' || code === 'service-not-allowed') {
        showHint('Microphone permission denied. Allow microphone access in browser settings.')
      } else if (code === 'audio-capture') {
        showHint('No microphone was found on this device.')
      } else if (code === 'no-speech') {
        showHint('No speech detected. Please try speaking again.')
      } else if (code && code !== 'aborted') {
        showHint('Voice recognition failed. Please try typing or speaking again.')
      }
    }
    rec.onend = () => {
      updateListening(false)
      recRef.current = null
    }

    try {
      rec.start()
    } catch {
      updateListening(false)
      recRef.current = null
      showHint('Unable to start microphone input.')
    }
  }

  return (
    <div className="relative inline-flex items-center gap-1">
      <button
        type="button"
        onClick={handleToggleLocale}
        disabled={listening}
        aria-label={`Voice language mode: ${voiceLang === 'hi-IN' ? 'Hindi and Hinglish' : 'English'}. Click to switch.`}
        title={
          voiceLang === 'hi-IN'
            ? 'Voice language: Hindi / Hinglish (hi-IN) — click to switch to English (en-IN)'
            : 'Voice language: English (en-IN) — click to switch to Hindi / Hinglish (hi-IN)'
        }
        className="px-2 py-2 rounded-xl border border-[#C8B99A]/25 bg-[#151515] text-[10px] font-mono font-semibold text-[#C8B99A] hover:border-[#C8B99A] hover:text-[#F3EFE7] disabled:opacity-50 transition-colors"
      >
        {voiceLang === 'hi-IN' ? 'HI/EN' : 'EN'}
      </button>

      <button
        type="button"
        onClick={handleToggle}
        aria-label={listening ? 'Stop voice search' : ariaLabel}
        aria-pressed={listening}
        title={
          listening
            ? 'Listening... Click to stop'
            : `Voice input (${voiceLang === 'hi-IN' ? 'Hindi / Hinglish' : 'English'})`
        }
        className={`p-2.5 rounded-xl border transition-colors inline-flex items-center gap-1.5 ${
          listening
            ? 'bg-[#C8B99A] text-[#151515] border-[#C8B99A]'
            : 'bg-[#151515] text-[#C8B99A] border-[#C8B99A]/25 hover:border-[#C8B99A] hover:text-[#F3EFE7]'
        } ${className}`}
      >
        {listening ? <MicOff className="w-4 h-4 animate-pulse" /> : <Mic className="w-4 h-4" />}
      </button>
      {hint && (
        <div
          role="status"
          className="absolute bottom-full right-0 mb-2 px-3 py-1.5 rounded-lg bg-[#252525] border border-[#C8B99A]/55 text-[#F3EFE7] text-xs whitespace-nowrap shadow-md z-20"
        >
          {hint}
        </div>
      )}
    </div>
  )
}
