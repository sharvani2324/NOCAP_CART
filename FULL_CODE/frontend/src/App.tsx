import React from 'react'
import { Compass, GitCompare, Loader2, MessageSquare, X } from 'lucide-react'
import { Sidebar } from './components/Sidebar'
import { AppProvider, useApp } from './context/AppContext'
import { ChatWorkspace } from './pages/ChatWorkspace'
import { ComparisonPage } from './pages/ComparisonPage'
import { LandingPage } from './pages/LandingPage'
import { ProductDiscoveryPage } from './pages/ProductDiscoveryPage'
import { ProductDetailModal } from './products/ProductDetailModal'

const AppShell: React.FC = () => {
  const {
    view,
    setView,
    compareList,
    aiNavigationEnabled,
    navVoiceState,
    navVoiceStatusText,
    navVoiceTranscript,
    navVoiceFeedback,
    navVoiceError,
    retryAiNavigationVoice,
    setAiNavigationOff,
  } = useApp()

  const voiceStatusOverlay =
    (aiNavigationEnabled || navVoiceState !== 'IDLE') && view !== 'chat' ? (
      <div
        role="status"
        aria-label="AI Navigation voice status"
        className="fixed bottom-4 left-1/2 -translate-x-1/2 z-50 max-w-2xl w-[calc(100%-2rem)] rounded-full bg-[#151515]/95 backdrop-blur-md border border-[#C8B99A]/40 shadow-xl shadow-black/60 px-4 py-2 flex items-center justify-between gap-2 text-xs"
      >
        <div className="flex items-center gap-2 min-w-0">
          {navVoiceState === 'INITIALIZING' || navVoiceState === 'PROCESSING' ? (
            <Loader2 className="w-4 h-4 text-[#C8B99A] animate-spin shrink-0" />
          ) : (
            <Compass
              className={`w-4 h-4 shrink-0 ${
                navVoiceState === 'LISTENING'
                  ? 'text-[#C8B99A] animate-pulse'
                  : navVoiceState === 'ERROR'
                    ? 'text-red-300'
                    : 'text-[#C8B99A]'
              }`}
            />
          )}
          <span className={`truncate ${navVoiceError ? 'text-red-200' : 'text-[#C8B99A]'}`}>
            {navVoiceError ||
              (navVoiceTranscript
                ? `${navVoiceStatusText || 'Listening...'} — "${navVoiceTranscript}"`
                : navVoiceStatusText || navVoiceFeedback || 'Listening...')}
          </span>
        </div>
        <div className="flex items-center gap-1.5 shrink-0">
          {navVoiceState === 'ERROR' && (
            <button
              type="button"
              onClick={retryAiNavigationVoice}
              className="px-2.5 py-1 rounded-full bg-[#C8B99A] text-[#151515] font-semibold text-[11px]"
            >
              Retry
            </button>
          )}
          <button
            type="button"
            onClick={() => setView('chat')}
            className="px-2.5 py-1 rounded-full bg-[#252525] border border-[#C8B99A]/35 text-[#F3EFE7] hover:border-[#C8B99A] inline-flex items-center gap-1 text-[11px] font-semibold"
          >
            <MessageSquare className="w-3 h-3" />
            AI Assistant
          </button>
          <button
            type="button"
            onClick={setAiNavigationOff}
            aria-label="Turn off AI Navigation"
            className="p-1 rounded-full text-[#A9A39A] hover:text-[#F3EFE7]"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>
    ) : null

  if (view === 'landing') {
    return (
      <>
        <LandingPage />
        <ProductDetailModal />
        {voiceStatusOverlay}
      </>
    )
  }

  return (
    <div className="min-h-screen flex bg-[#151515] text-[#F3EFE7]">
      <Sidebar />

      <main className="flex-1 min-w-0 relative">
        {view === 'chat' && <ChatWorkspace />}
        {view === 'discover' && <ProductDiscoveryPage />}
        {view === 'compare' && <ComparisonPage />}

        {voiceStatusOverlay}

        {compareList.length > 0 && view !== 'compare' && (
          <button
            type="button"
            onClick={() => setView('compare')}
            className="fixed bottom-5 right-5 z-40 px-4 py-2.5 rounded-full bg-[#C8B99A] hover:bg-[#F3EFE7] text-[#151515] text-xs font-semibold shadow-lg shadow-black/50 flex items-center gap-2 border border-[#C8B99A]/60 transition-colors"
          >
            <GitCompare className="w-4 h-4 text-[#151515]" />
            Compare Selected ({compareList.length})
          </button>
        )}
      </main>

      <ProductDetailModal />
    </div>
  )
}

export function App() {
  return (
    <AppProvider>
      <AppShell />
    </AppProvider>
  )
}

export default App
