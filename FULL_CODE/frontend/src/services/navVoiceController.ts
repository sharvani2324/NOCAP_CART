import { api } from './api'
import {
  acquireProcessedMicStream,
  DEFAULT_NAV_VOICE_CONFIG,
  NavAudioVad,
  validateNavTranscript,
  type AcquiredMicSession,
  type AudioConstraintSupport,
  type CapturedSpeechSegment,
  type NavVoiceConfig,
} from './navAudioVad'

export type NavVoiceState = 'IDLE' | 'INITIALIZING' | 'LISTENING' | 'PROCESSING' | 'ERROR'
export type NavVoiceLang = 'en-IN' | 'hi-IN'

export interface NavVoiceSnapshot {
  state: NavVoiceState
  statusText: string
  transcript: string
  error: string | null
  lang: NavVoiceLang
}

export interface NavVoiceControllerCallbacks {
  onCommand: (transcript: string, setExecutionStage: (text: string) => void) => Promise<void>
  onSnapshotChange: (snapshot: NavVoiceSnapshot) => void
}

/**
 * Single-button processed-audio AI Navigation voice controller.
 * Captures filtered nearby speech via Web Audio VAD and transcribes on /api/voice/transcribe.
 */
export class NavVoiceController {
  private callbacks: NavVoiceControllerCallbacks
  private config: NavVoiceConfig
  private micSession: AcquiredMicSession | null = null
  private audioVad: NavAudioVad | null = null

  private state: NavVoiceState = 'IDLE'
  private statusText = ''
  private transcript = ''
  private error: string | null = null
  private lang: NavVoiceLang = 'en-IN'

  private wanted = false
  private epoch = 0
  private lastCommandText = ''
  private lastCommandAt = 0
  private audioSupport: AudioConstraintSupport | null = null
  private noSpeechTimer: number | null = null

  constructor(callbacks: NavVoiceControllerCallbacks, config: NavVoiceConfig = DEFAULT_NAV_VOICE_CONFIG) {
    this.callbacks = callbacks
    this.config = config
  }

  public configure(partial: Partial<NavVoiceConfig>): void {
    this.config = { ...this.config, ...partial }
    this.audioVad?.updateConfig(partial)
  }

  public getAudioSupport(): AudioConstraintSupport | null {
    return this.audioSupport
  }

  public getSnapshot(): NavVoiceSnapshot {
    return {
      state: this.state,
      statusText: this.statusText,
      transcript: this.transcript,
      error: this.error,
      lang: this.lang,
    }
  }

  private emit(): void {
    this.callbacks.onSnapshotChange(this.getSnapshot())
  }

  private releaseAudioPipeline(): void {
    this.clearNoSpeechTimer()
    if (this.audioVad) {
      this.audioVad.stop()
      this.audioVad = null
    }
    if (this.micSession) {
      this.micSession.release()
      this.micSession = null
    }
    this.audioSupport = null
  }

  private clearNoSpeechTimer(): void {
    if (this.noSpeechTimer !== null) {
      window.clearTimeout(this.noSpeechTimer)
      this.noSpeechTimer = null
    }
  }

  private resetNoSpeechTimer(myEpoch: number): void {
    this.clearNoSpeechTimer()
    this.noSpeechTimer = window.setTimeout(() => {
      if (myEpoch !== this.epoch || !this.wanted || this.state !== 'LISTENING') return
      this.statusText = 'No speech detected — still listening...'
      this.emit()
    }, 12000)
  }

  private async handleCapturedSegment(segment: CapturedSpeechSegment, myEpoch: number): Promise<void> {
    if (myEpoch !== this.epoch || !this.wanted) return
    if (this.state === 'PROCESSING') return

    this.clearNoSpeechTimer()
    this.state = 'PROCESSING'
    this.statusText = 'Processing command...'
    this.error = null
    this.audioVad?.setPaused(true)
    this.emit()

    const timeoutAbort = new AbortController()
    const timeoutId = window.setTimeout(() => timeoutAbort.abort(), 12000)

    try {
      const apiLang = this.lang === 'hi-IN' ? 'hi' : 'en'
      const res = await api.transcribeNavAudio(segment.wavBlob, {
        language: apiLang,
        mode: 'auto',
        signal: timeoutAbort.signal,
      })

      if (myEpoch !== this.epoch || !this.wanted) return

      if (!res.ok || res.unclear) {
        this.state = 'LISTENING'
        this.transcript = ''
        this.statusText = res.reason || 'Could not recognise speech — please try again'
        this.resetNoSpeechTimer(myEpoch)
        this.emit()
        return
      }

      const validation = validateNavTranscript(res.transcript, res.confidence, this.config)
      if (!validation.valid) {
        this.state = 'LISTENING'
        this.transcript = ''
        this.statusText = validation.reason || 'Could not recognise speech — please try again'
        this.resetNoSpeechTimer(myEpoch)
        this.emit()
        return
      }

      const cleaned = res.transcript.replace(/\s+/g, ' ').trim()
      const now = Date.now()
      if (cleaned.toLowerCase() === this.lastCommandText.toLowerCase() && now - this.lastCommandAt < 2500) {
        this.state = 'LISTENING'
        this.statusText = 'Listening...'
        this.resetNoSpeechTimer(myEpoch)
        this.emit()
        return
      }

      this.lastCommandText = cleaned
      this.lastCommandAt = now
      this.transcript = cleaned
      this.statusText = 'Command recognised — Navigating...'
      this.emit()

      await this.callbacks.onCommand(cleaned, (stageText) => {
        if (myEpoch !== this.epoch) return
        this.statusText = stageText
        this.emit()
      })

      if (myEpoch !== this.epoch || !this.wanted) return
      this.state = 'LISTENING'
      this.statusText = 'Listening...'
      this.resetNoSpeechTimer(myEpoch)
      this.emit()
    } catch (err) {
      if (myEpoch !== this.epoch || !this.wanted) return
      if (err instanceof DOMException && err.name === 'AbortError') {
        this.state = 'LISTENING'
        this.statusText = 'Recognition timed out — please try again'
        this.resetNoSpeechTimer(myEpoch)
        this.emit()
        return
      }
      const msg = err instanceof Error ? err.message : 'Recognition service error.'
      const lower = msg.toLowerCase()
      if (lower.includes('failed to fetch') || lower.includes('network') || lower.includes('unavailable')) {
        this.state = 'ERROR'
        this.statusText = 'Recognition service unavailable'
        this.error = 'Speech recognition service error — check backend connection and click Retry.'
      } else {
        this.state = 'LISTENING'
        this.statusText = `Could not recognise speech — ${msg}`
        this.resetNoSpeechTimer(myEpoch)
      }
      this.emit()
    } finally {
      window.clearTimeout(timeoutId)
      if (myEpoch === this.epoch && this.wanted && this.audioVad && this.state !== 'ERROR') {
        this.audioVad.setPaused(false)
      }
    }
  }

  public async start(): Promise<void> {
    if (this.wanted && (this.state === 'INITIALIZING' || this.state === 'LISTENING')) {
      return
    }

    const myEpoch = ++this.epoch
    this.wanted = true
    this.state = 'INITIALIZING'
    this.statusText = 'Initializing microphone...'
    this.error = null
    this.transcript = ''
    this.emit()

    try {
      if (typeof navigator !== 'undefined' && navigator.permissions?.query) {
        try {
          const perm = await navigator.permissions.query({ name: 'microphone' as PermissionName })
          if (perm.state === 'denied') {
            this.state = 'ERROR'
            this.statusText = 'Microphone permission denied'
            this.error = 'Microphone permission denied. Allow microphone access in Chrome, then click Retry.'
            this.emit()
            return
          }
        } catch {
          // Permissions API query for microphone is optional across browsers
        }
      }

      const [session, voiceStatus] = await Promise.all([
        acquireProcessedMicStream(this.config),
        api.getVoiceStatus().catch(() => ({
          available: true,
          loaded: false,
          model_cached: false,
          engine: 'faster-whisper',
          error: null,
        })),
      ])

      if (myEpoch !== this.epoch || !this.wanted) {
        session.release()
        return
      }

      if (voiceStatus.error && !voiceStatus.available) {
        session.release()
        this.state = 'ERROR'
        this.statusText = 'Speech engine unavailable'
        this.error = voiceStatus.error
        this.emit()
        return
      }

      const vad = new NavAudioVad(this.config, {
        onSpeechSegment: (segment) => {
          void this.handleCapturedSegment(segment, myEpoch)
        },
        onVadActivityChange: (speechActive) => {
          if (myEpoch !== this.epoch || !this.wanted || this.state === 'PROCESSING') return
          if (speechActive) {
            this.clearNoSpeechTimer()
            this.statusText = 'Voice detected...'
          } else {
            this.resetNoSpeechTimer(myEpoch)
            this.statusText = 'Listening...'
          }
          this.emit()
        },
        onError: (reason) => {
          if (myEpoch !== this.epoch) return
          this.clearNoSpeechTimer()
          this.state = 'ERROR'
          this.statusText = 'Microphone audio error'
          this.error = reason
          this.emit()
        },
      })

      const started = await vad.start(session.stream)

      if (myEpoch !== this.epoch || !this.wanted) {
        vad.stop()
        session.release()
        return
      }

      if (!started) {
        vad.stop()
        session.release()
        this.state = 'ERROR'
        this.statusText = 'Browser audio capture unsupported'
        this.error = 'Web Audio processing could not start in this browser.'
        this.emit()
        return
      }

      this.micSession = session
      this.audioSupport = session.support
      this.audioVad = vad
      this.state = 'LISTENING'
      this.error = null
      this.statusText = 'Ready to listen'
      this.emit()

      window.setTimeout(() => {
        if (myEpoch === this.epoch && this.wanted && this.state === 'LISTENING' && this.statusText === 'Ready to listen') {
          this.statusText = 'Listening...'
          this.emit()
        }
      }, 280)
      this.resetNoSpeechTimer(myEpoch)
    } catch (err) {
      if (myEpoch !== this.epoch || !this.wanted) return
      this.releaseAudioPipeline()
      const msg = err instanceof Error ? err.message : 'Microphone initialization failed.'
      const lower = msg.toLowerCase()
      this.state = 'ERROR'
      if (lower.includes('denied') || lower.includes('notallowed') || lower.includes('permission')) {
        this.statusText = 'Microphone access denied'
        this.error = 'Microphone permission denied. Allow microphone access in Chrome, then click Retry.'
      } else if (lower.includes('notfound') || lower.includes('no device') || lower.includes('requested device')) {
        this.statusText = 'Microphone unavailable'
        this.error = 'No microphone was found on this device. Connect a microphone and click Retry.'
      } else if (lower.includes('unsupported') || lower.includes('getusermedia')) {
        this.statusText = 'Browser speech capture unsupported'
        this.error = msg
      } else {
        this.statusText = 'Microphone unavailable'
        this.error = msg
      }
      this.emit()
    }
  }

  public stop(nextStatusText = ''): void {
    this.epoch += 1
    this.wanted = false
    this.releaseAudioPipeline()
    this.state = 'IDLE'
    this.statusText = nextStatusText
    this.error = null
    this.emit()
  }

  public setLanguage(nextLang: NavVoiceLang): void {
    if (this.lang === nextLang) return
    this.lang = nextLang
    this.emit()
  }

  public async retry(): Promise<void> {
    this.stop()
    await this.start()
  }

  public dispose(): void {
    this.stop()
  }
}
