export interface NavVoiceConfig {
  noiseSuppression: boolean
  echoCancellation: boolean
  autoGainControl: boolean
  minSpeechRms: number
  snrRatioThreshold: number
  minPresenceBandRatio: number
  minPresenceToBoomRatio: number
  minZcr: number
  maxZcr: number
  startHoldMs: number
  endHangoverMs: number
  minVoicedSpeechMs: number
  preRollMs: number
  maxUtteranceMs: number
  minConfidence: number
}

export const DEFAULT_NAV_VOICE_CONFIG: NavVoiceConfig = {
  noiseSuppression: true,
  echoCancellation: true,
  autoGainControl: true,
  minSpeechRms: 0.004,
  snrRatioThreshold: 1.45,
  minPresenceBandRatio: 0.18,
  minPresenceToBoomRatio: 0.25,
  minZcr: 0.005,
  maxZcr: 0.42,
  startHoldMs: 75,
  endHangoverMs: 620,
  minVoicedSpeechMs: 140,
  preRollMs: 420,
  maxUtteranceMs: 12000,
  minConfidence: 0.30,
}

export interface AudioConstraintSupport {
  supportedByBrowser: {
    noiseSuppression: boolean
    echoCancellation: boolean
    autoGainControl: boolean
  }
  activeOnDevice: {
    noiseSuppression: boolean
    echoCancellation: boolean
    autoGainControl: boolean
  }
}

export interface AcquiredMicSession {
  stream: MediaStream
  support: AudioConstraintSupport
  release: () => void
}

export interface SpeechSegmentMeta {
  durationMs: number
  voicedMs: number
  peakRms: number
  noiseFloorRms: number
  estimatedSnr: number
  presenceBandRatio: number
  presenceToBoomRatio: number
}

export interface CapturedSpeechSegment {
  wavBlob: Blob
  meta: SpeechSegmentMeta
}

export interface TranscriptValidationResult {
  valid: boolean
  reason?: string
}

const VALID_SHORT_NAV_COMMANDS = new Set(['home', 'compare', 'reset', 'back', 'stop'])
const IGNORED_STANDALONE_FILLERS = new Set([
  'hi',
  'hello',
  'hey',
  'ok',
  'okay',
  'yeah',
  'yes',
  'no',
  'wait',
  'sorry',
  'thanks',
  'thank',
  'hmm',
  'uh',
  'um',
  'bye',
  'please',
  'achha',
  'haan',
])
const GARBAGE_MIXED_TOKEN_RE = /^(?=.*[a-zA-Z])(?=.*\d)[a-zA-Z0-9]{4,}$/

/**
 * Multi-feature foreground speech frame check:
 * Combines SNR above adaptive noise floor, minimum amplitude, articulate vocal
 * presence (750-3400 Hz) relative to reverberant room boom (130-400 Hz), and ZCR.
 */
export function isNearbyClearSpeechFrame(
  rms: number,
  noiseFloor: number,
  presenceBandRatio: number,
  presenceToBoomRatio: number,
  zcr: number,
  cfg: NavVoiceConfig = DEFAULT_NAV_VOICE_CONFIG,
): boolean {
  const snr = rms / Math.max(noiseFloor, 0.004)
  return (
    rms >= cfg.minSpeechRms &&
    snr >= cfg.snrRatioThreshold &&
    presenceBandRatio >= cfg.minPresenceBandRatio &&
    presenceToBoomRatio >= cfg.minPresenceToBoomRatio &&
    zcr >= cfg.minZcr &&
    zcr <= cfg.maxZcr
  )
}

export function validateNavTranscript(
  rawText: string,
  confidence: number | undefined,
  cfg: NavVoiceConfig = DEFAULT_NAV_VOICE_CONFIG,
): TranscriptValidationResult {
  const trimmed = rawText.replace(/\s+/g, ' ').trim()
  if (!trimmed) {
    return { valid: false, reason: 'Unclear speech — please speak closer to the microphone.' }
  }

  if (typeof confidence === 'number' && !Number.isNaN(confidence) && confidence < cfg.minConfidence) {
    return { valid: false, reason: 'Low speech clarity — please speak closer to the microphone.' }
  }

  const alphaNum = trimmed.replace(/[^a-zA-Z0-9\u0900-\u097F]/g, '')
  if (alphaNum.length < 3) {
    return { valid: false, reason: 'Background sound ignored.' }
  }

  const words = trimmed.toLowerCase().split(/\s+/).filter(Boolean)
  if (words.length === 1) {
    const word = words[0].replace(/[^a-z0-9\u0900-\u097F]/gi, '')
    if (IGNORED_STANDALONE_FILLERS.has(word)) {
      return { valid: false, reason: 'Background filler ignored — speak a complete navigation command.' }
    }
    if (GARBAGE_MIXED_TOKEN_RE.test(word) && (confidence ?? 0) < 0.88) {
      return { valid: false, reason: 'Background fragment ignored — please repeat your command.' }
    }
    if (!VALID_SHORT_NAV_COMMANDS.has(word) && (word.length < 4 || (confidence ?? 0) < 0.62)) {
      return { valid: false, reason: 'Incomplete word ignored — please speak a full command.' }
    }
  }

  return { valid: true }
}

export async function acquireProcessedMicStream(
  cfg: NavVoiceConfig = DEFAULT_NAV_VOICE_CONFIG,
): Promise<AcquiredMicSession> {
  if (typeof navigator === 'undefined' || !navigator.mediaDevices?.getUserMedia) {
    throw new Error('Microphone capture API (getUserMedia) is not supported in this browser.')
  }

  const supported =
    typeof navigator.mediaDevices.getSupportedConstraints === 'function'
      ? navigator.mediaDevices.getSupportedConstraints()
      : ({} as MediaTrackSupportedConstraints)

  const audioConstraints: MediaTrackConstraints = {
    channelCount: { ideal: 1 },
    sampleRate: { ideal: 16000 },
  }
  if (supported.noiseSuppression) audioConstraints.noiseSuppression = { ideal: cfg.noiseSuppression }
  if (supported.echoCancellation) audioConstraints.echoCancellation = { ideal: cfg.echoCancellation }
  if (supported.autoGainControl) audioConstraints.autoGainControl = { ideal: cfg.autoGainControl }

  const stream = await navigator.mediaDevices.getUserMedia({ audio: audioConstraints })
  const track = stream.getAudioTracks()[0]
  const settings = track && typeof track.getSettings === 'function' ? track.getSettings() : {}

  const support: AudioConstraintSupport = {
    supportedByBrowser: {
      noiseSuppression: Boolean(supported.noiseSuppression),
      echoCancellation: Boolean(supported.echoCancellation),
      autoGainControl: Boolean(supported.autoGainControl),
    },
    activeOnDevice: {
      noiseSuppression: Boolean(settings.noiseSuppression),
      echoCancellation: Boolean(settings.echoCancellation),
      autoGainControl: Boolean(settings.autoGainControl),
    },
  }

  return {
    stream,
    support,
    release: () => {
      stream.getTracks().forEach((t) => {
        try {
          t.stop()
        } catch {
          // ignore
        }
      })
    },
  }
}

export function downsampleFloat32(samples: Float32Array, sourceRate: number, targetRate = 16000): Float32Array {
  if (samples.length === 0 || sourceRate === targetRate) return samples
  const ratio = sourceRate / targetRate
  const targetLen = Math.max(1, Math.round(samples.length / ratio))
  const out = new Float32Array(targetLen)
  for (let i = 0; i < targetLen; i += 1) {
    const pos = i * ratio
    const idx = Math.floor(pos)
    const frac = pos - idx
    const a = samples[idx] ?? 0
    const b = samples[Math.min(idx + 1, samples.length - 1)] ?? a
    out[i] = a + (b - a) * frac
  }
  return out
}

export function encodeFloat32ToWavBlob(samples: Float32Array, sampleRate = 16000): Blob {
  const bytesPerSample = 2
  const dataLength = samples.length * bytesPerSample
  const buffer = new ArrayBuffer(44 + dataLength)
  const view = new DataView(buffer)

  const writeString = (offset: number, str: string) => {
    for (let i = 0; i < str.length; i += 1) {
      view.setUint8(offset + i, str.charCodeAt(i))
    }
  }

  writeString(0, 'RIFF')
  view.setUint32(4, 36 + dataLength, true)
  writeString(8, 'WAVE')
  writeString(12, 'fmt ')
  view.setUint32(16, 16, true)
  view.setUint16(20, 1, true)
  view.setUint16(22, 1, true)
  view.setUint32(24, sampleRate, true)
  view.setUint32(28, sampleRate * bytesPerSample, true)
  view.setUint16(32, bytesPerSample, true)
  view.setUint16(34, 16, true)
  writeString(36, 'data')
  view.setUint32(40, dataLength, true)

  let offset = 44
  for (let i = 0; i < samples.length; i += 1) {
    const clamped = Math.max(-1, Math.min(1, samples[i]))
    const intSample = clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff
    view.setInt16(offset, Math.round(intSample), true)
    offset += 2
  }

  return new Blob([buffer], { type: 'audio/wav' })
}

function concatFloat32Chunks(chunks: Float32Array[]): Float32Array {
  const total = chunks.reduce((acc, c) => acc + c.length, 0)
  const merged = new Float32Array(total)
  let offset = 0
  for (const chunk of chunks) {
    merged.set(chunk, offset)
    offset += chunk.length
  }
  return merged
}

function computeZeroCrossingRate(samples: Float32Array): number {
  if (samples.length < 2) return 0
  let crossings = 0
  for (let i = 1; i < samples.length; i += 1) {
    if ((samples[i - 1] >= 0 && samples[i] < 0) || (samples[i - 1] < 0 && samples[i] >= 0)) {
      crossings += 1
    }
  }
  return crossings / (samples.length - 1)
}

function computeRms(buf: Float32Array): number {
  let sq = 0
  for (let i = 0; i < buf.length; i += 1) {
    sq += buf[i] * buf[i]
  }
  return Math.sqrt(sq / Math.max(1, buf.length))
}

const WORKLET_PROCESSOR_CODE = `
class NavPcmCaptureProcessor extends AudioWorkletProcessor {
  process(inputs) {
    const input = inputs && inputs[0] && inputs[0][0];
    if (input && input.length > 0) {
      this.port.postMessage(new Float32Array(input));
    }
    return true;
  }
}
registerProcessor('nav-pcm-capture-processor', NavPcmCaptureProcessor);
`

export interface NavAudioPipelineCallbacks {
  onSpeechSegment?: (segment: CapturedSpeechSegment) => void
  onVadActivityChange?: (speechActive: boolean) => void
  onError?: (reason: string) => void
}

/**
 * Web Audio pipeline tuned to prioritize nearby, articulate direct speech:
 *   HighPass(130 Hz) -> LowPass(3900 Hz) -> Multi-Band Spectral/SNR/ZCR VAD -> 16 kHz PCM WAV
 * Keeps raw dynamic contrast intact (no compressor / no AGC) so distant background speech stays attenuated.
 */
export class NavAudioVad {
  private ctx: AudioContext | null = null
  private source: MediaStreamAudioSourceNode | null = null
  private highPass: BiquadFilterNode | null = null
  private lowPass: BiquadFilterNode | null = null
  private boomFilter: BiquadFilterNode | null = null
  private presenceFilter: BiquadFilterNode | null = null
  private wideAnalyser: AnalyserNode | null = null
  private boomAnalyser: AnalyserNode | null = null
  private presenceAnalyser: AnalyserNode | null = null
  private captureNode: AudioNode | null = null
  private silentSink: GainNode | null = null
  private workletUrl: string | null = null

  private wideBuf: Float32Array<ArrayBuffer> | null = null
  private boomBuf: Float32Array<ArrayBuffer> | null = null
  private presenceBuf: Float32Array<ArrayBuffer> | null = null
  private timer: number | null = null

  private capturePaused = false
  private noiseFloorRms = 0.008
  private consecutiveSpeechStartMs = 0
  private lastTickMs = 0

  private preRollChunks: Float32Array[] = []
  private preRollSamples = 0
  private autoCapturing = false
  private autoChunks: Float32Array[] = []
  private autoStartMs = 0
  private autoLastSpeechMs = 0
  private autoVoicedMs = 0
  private autoPeakRms = 0
  private autoFrameRmsList: number[] = []
  private autoPresenceRatios: number[] = []
  private autoPresenceBoomRatios: number[] = []
  private currentSpeechDetected = false

  constructor(
    private cfg: NavVoiceConfig = DEFAULT_NAV_VOICE_CONFIG,
    private callbacks: NavAudioPipelineCallbacks = {},
  ) {}

  setPaused(paused: boolean) {
    this.capturePaused = paused
    if (paused) {
      this.resetUtterance()
    }
  }

  updateConfig(partial: Partial<NavVoiceConfig>) {
    this.cfg = { ...this.cfg, ...partial }
  }

  async start(stream: MediaStream): Promise<boolean> {
    this.stop()
    const AudioCtx =
      window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext
    if (!AudioCtx) return false

    try {
      const ctx = new AudioCtx()
      if (ctx.state === 'suspended') {
        await ctx.resume()
      }

      const source = ctx.createMediaStreamSource(stream)

      const highPass = ctx.createBiquadFilter()
      highPass.type = 'highpass'
      highPass.frequency.value = 80
      highPass.Q.value = 0.707

      const lowPass = ctx.createBiquadFilter()
      lowPass.type = 'lowpass'
      lowPass.frequency.value = 3900
      lowPass.Q.value = 0.707

      const wideAnalyser = ctx.createAnalyser()
      wideAnalyser.fftSize = 1024

      // Low room-boom / reverberant band (~130 - 400 Hz)
      const boomFilter = ctx.createBiquadFilter()
      boomFilter.type = 'bandpass'
      boomFilter.frequency.value = 250
      boomFilter.Q.value = 1.0
      const boomAnalyser = ctx.createAnalyser()
      boomAnalyser.fftSize = 1024

      // Crisp vocal presence band (~750 - 3400 Hz)
      const presenceFilter = ctx.createBiquadFilter()
      presenceFilter.type = 'bandpass'
      presenceFilter.frequency.value = 1650
      presenceFilter.Q.value = 0.75
      const presenceAnalyser = ctx.createAnalyser()
      presenceAnalyser.fftSize = 1024

      const silentSink = ctx.createGain()
      silentSink.gain.value = 0

      source.connect(highPass)
      highPass.connect(lowPass)

      lowPass.connect(wideAnalyser)
      lowPass.connect(boomFilter)
      boomFilter.connect(boomAnalyser)
      lowPass.connect(presenceFilter)
      presenceFilter.connect(presenceAnalyser)

      let captureNode: AudioNode
      if (typeof ctx.audioWorklet !== 'undefined' && typeof AudioWorkletNode !== 'undefined') {
        const blob = new Blob([WORKLET_PROCESSOR_CODE], { type: 'application/javascript' })
        this.workletUrl = URL.createObjectURL(blob)
        await ctx.audioWorklet.addModule(this.workletUrl)
        const worklet = new AudioWorkletNode(ctx, 'nav-pcm-capture-processor')
        worklet.port.onmessage = (event: MessageEvent<Float32Array>) => {
          this.handleProcessedPcmBlock(event.data, ctx.sampleRate)
        }
        captureNode = worklet
      } else {
        const scriptProc = ctx.createScriptProcessor(2048, 1, 1)
        scriptProc.onaudioprocess = (ev) => {
          const channel = ev.inputBuffer.getChannelData(0)
          this.handleProcessedPcmBlock(new Float32Array(channel), ctx.sampleRate)
        }
        captureNode = scriptProc
      }

      lowPass.connect(captureNode)
      captureNode.connect(silentSink)
      silentSink.connect(ctx.destination)

      this.ctx = ctx
      this.source = source
      this.highPass = highPass
      this.lowPass = lowPass
      this.wideAnalyser = wideAnalyser
      this.boomFilter = boomFilter
      this.boomAnalyser = boomAnalyser
      this.presenceFilter = presenceFilter
      this.presenceAnalyser = presenceAnalyser
      this.captureNode = captureNode
      this.silentSink = silentSink

      this.wideBuf = new Float32Array(new ArrayBuffer(wideAnalyser.fftSize * 4))
      this.boomBuf = new Float32Array(new ArrayBuffer(boomAnalyser.fftSize * 4))
      this.presenceBuf = new Float32Array(new ArrayBuffer(presenceAnalyser.fftSize * 4))

      this.noiseFloorRms = 0.008
      this.lastTickMs = performance.now()
      this.preRollChunks = []
      this.preRollSamples = 0
      this.resetUtterance()

      this.timer = window.setInterval(() => this.sampleFrame(), 30)
      return true
    } catch (err) {
      this.stop()
      const msg = err instanceof Error ? err.message : 'Web Audio pipeline initialization failed.'
      this.callbacks.onError?.(msg)
      return false
    }
  }

  private handleProcessedPcmBlock(block: Float32Array, sourceRate: number) {
    if (!block || block.length === 0) return
    const pcm16k = downsampleFloat32(block, sourceRate, 16000)

    this.preRollChunks.push(pcm16k)
    this.preRollSamples += pcm16k.length
    const maxPreRollSamples = Math.round((this.cfg.preRollMs / 1000) * 16000)
    while (this.preRollSamples > maxPreRollSamples && this.preRollChunks.length > 1) {
      const removed = this.preRollChunks.shift()
      if (removed) this.preRollSamples -= removed.length
    }

    if (!this.capturePaused && this.autoCapturing) {
      this.autoChunks.push(pcm16k)
    }
  }

  private sampleFrame() {
    if (
      !this.wideAnalyser ||
      !this.boomAnalyser ||
      !this.presenceAnalyser ||
      !this.wideBuf ||
      !this.boomBuf ||
      !this.presenceBuf
    ) {
      return
    }

    this.wideAnalyser.getFloatTimeDomainData(this.wideBuf)
    this.boomAnalyser.getFloatTimeDomainData(this.boomBuf)
    this.presenceAnalyser.getFloatTimeDomainData(this.presenceBuf)

    const rms = computeRms(this.wideBuf)
    const boomRms = computeRms(this.boomBuf)
    const presenceRms = computeRms(this.presenceBuf)
    const presenceBandRatio = presenceRms / Math.max(rms, 1e-5)
    const presenceToBoomRatio = presenceRms / Math.max(boomRms, 1e-5)
    const zcr = computeZeroCrossingRate(this.wideBuf)

    const now = performance.now()
    const dt = Math.max(10, Math.min(100, now - this.lastTickMs))
    this.lastTickMs = now

    const foreground = isNearbyClearSpeechFrame(
      rms,
      this.noiseFloorRms,
      presenceBandRatio,
      presenceToBoomRatio,
      zcr,
      this.cfg,
    )

    // Continuously adapt ambient background floor when strong foreground speech is not present
    if (!foreground && rms < this.noiseFloorRms * 1.75) {
      const alpha = rms < this.noiseFloorRms ? 0.08 : 0.03
      this.noiseFloorRms = Math.max(0.004, Math.min(0.05, this.noiseFloorRms * (1 - alpha) + rms * alpha))
    }

    if (this.capturePaused) {
      this.updateSpeechUiFlag(false)
      return
    }

    if (foreground) {
      this.consecutiveSpeechStartMs += dt
      this.autoLastSpeechMs = now

      if (!this.autoCapturing && this.consecutiveSpeechStartMs >= this.cfg.startHoldMs) {
        this.autoCapturing = true
        this.autoStartMs = now - this.cfg.preRollMs
        this.autoChunks = [...this.preRollChunks]
        this.autoVoicedMs = this.consecutiveSpeechStartMs
        this.autoPeakRms = rms
        this.autoFrameRmsList = [rms]
        this.autoPresenceRatios = [presenceBandRatio]
        this.autoPresenceBoomRatios = [presenceToBoomRatio]
        this.updateSpeechUiFlag(true)
      } else if (this.autoCapturing) {
        this.autoVoicedMs += dt
        if (rms > this.autoPeakRms) this.autoPeakRms = rms
        this.autoFrameRmsList.push(rms)
        this.autoPresenceRatios.push(presenceBandRatio)
        this.autoPresenceBoomRatios.push(presenceToBoomRatio)
      }
    } else {
      this.consecutiveSpeechStartMs = 0
      if (this.autoCapturing) {
        this.autoFrameRmsList.push(rms)
        const silentFor = now - this.autoLastSpeechMs
        const totalFor = now - this.autoStartMs
        if (silentFor >= this.cfg.endHangoverMs || totalFor >= this.cfg.maxUtteranceMs) {
          this.finalizeUtterance(now)
        }
      }
    }
  }

  private updateSpeechUiFlag(active: boolean) {
    if (this.currentSpeechDetected !== active) {
      this.currentSpeechDetected = active
      this.callbacks.onVadActivityChange?.(active)
    }
  }

  private finalizeUtterance(now: number) {
    const durationMs = Math.max(0, now - this.autoStartMs)
    const voicedMs = this.autoVoicedMs
    const peakRms = this.autoPeakRms
    const meanPresenceRatio =
      this.autoPresenceRatios.length > 0
        ? this.autoPresenceRatios.reduce((a, b) => a + b, 0) / this.autoPresenceRatios.length
        : 0
    const meanPresenceBoomRatio =
      this.autoPresenceBoomRatios.length > 0
        ? this.autoPresenceBoomRatios.reduce((a, b) => a + b, 0) / this.autoPresenceBoomRatios.length
        : 0
    const frameRms = this.autoFrameRmsList
    const chunks = this.autoChunks

    this.resetUtterance()

    if (voicedMs < this.cfg.minVoicedSpeechMs || durationMs < 200 || chunks.length === 0) {
      return
    }

    const merged = concatFloat32Chunks(chunks)
    if (merged.length < 16000 * 0.2) return

    const wavBlob = encodeFloat32ToWavBlob(merged, 16000)
    const meta: SpeechSegmentMeta = {
      durationMs: Math.round(durationMs),
      voicedMs: Math.round(voicedMs),
      peakRms: Number(peakRms.toFixed(4)),
      noiseFloorRms: Number(this.noiseFloorRms.toFixed(4)),
      estimatedSnr: Number((peakRms / Math.max(this.noiseFloorRms, 0.004)).toFixed(2)),
      presenceBandRatio: Number(meanPresenceRatio.toFixed(3)),
      presenceToBoomRatio: Number(meanPresenceBoomRatio.toFixed(3)),
    }
    this.callbacks.onSpeechSegment?.({ wavBlob, meta })
  }

  private resetUtterance() {
    this.autoCapturing = false
    this.autoChunks = []
    this.autoVoicedMs = 0
    this.autoPeakRms = 0
    this.autoFrameRmsList = []
    this.autoPresenceRatios = []
    this.autoPresenceBoomRatios = []
    this.consecutiveSpeechStartMs = 0
    this.updateSpeechUiFlag(false)
  }

  stop() {
    if (this.timer !== null) {
      window.clearInterval(this.timer)
      this.timer = null
    }
    this.resetUtterance()

    for (const node of [
      this.captureNode,
      this.silentSink,
      this.presenceAnalyser,
      this.presenceFilter,
      this.boomAnalyser,
      this.boomFilter,
      this.wideAnalyser,
      this.lowPass,
      this.highPass,
      this.source,
    ]) {
      try {
        node?.disconnect()
      } catch {
        // ignore
      }
    }
    this.captureNode = null
    this.silentSink = null
    this.presenceAnalyser = null
    this.presenceFilter = null
    this.boomAnalyser = null
    this.boomFilter = null
    this.wideAnalyser = null
    this.lowPass = null
    this.highPass = null
    this.source = null

    if (this.workletUrl) {
      URL.revokeObjectURL(this.workletUrl)
      this.workletUrl = null
    }
    if (this.ctx) {
      this.ctx.close().catch(() => {})
      this.ctx = null
    }
    this.wideBuf = null
    this.boomBuf = null
    this.presenceBuf = null
  }
}
