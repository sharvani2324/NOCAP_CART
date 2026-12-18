import React from 'react'
import {
  GitCompare,
  Home,
  MessageSquare,
  Plus,
  Search,
  Sparkles,
} from 'lucide-react'
import { useApp } from '../context/AppContext'
import { BrandLogo } from './BrandLogo'

export const Sidebar: React.FC = () => {
  const {
    view,
    setView,
    startNewChat,
    conversations,
    conversationId,
    loadConversation,
    compareList,
    health,
  } = useApp()

  const navItems = [
    { id: 'chat' as const, label: 'AI Assistant', icon: MessageSquare },
    { id: 'discover' as const, label: 'Product Discovery', icon: Search },
    { id: 'compare' as const, label: 'Compare Products', icon: GitCompare, badge: compareList.length },
  ]

  return (
    <aside className="w-72 shrink-0 bg-[#252525] text-[#F3EFE7] flex flex-col justify-between border-r border-[#C8B99A]/15 min-h-screen">
      <div className="p-5 space-y-5 overflow-y-auto">
        <div className="flex items-center justify-between">
          <button type="button" onClick={() => setView('landing')} className="text-left">
            <BrandLogo darkSurface />
          </button>
          <button
            type="button"
            onClick={() => setView('landing')}
            title="Home / Landing Page"
            className="p-2 rounded-lg text-[#C8B99A] hover:bg-[#151515]/80 hover:text-[#F3EFE7] transition-colors"
          >
            <Home className="w-4 h-4" />
          </button>
        </div>

        <button
          type="button"
          onClick={startNewChat}
          className="w-full py-2.5 px-4 rounded-xl bg-[#C8B99A] hover:bg-[#F3EFE7] text-[#151515] font-semibold text-sm flex items-center justify-center gap-2 shadow-sm shadow-black/40 transition-colors"
        >
          <Plus className="w-4 h-4" />
          New Chat
        </button>

        <nav className="space-y-1">
          {navItems.map((item) => {
            const Icon = item.icon
            const active = view === item.id
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setView(item.id)}
                className={`w-full px-3.5 py-2.5 rounded-xl text-sm font-medium flex items-center justify-between transition-colors border ${
                  active
                    ? 'bg-[#C8B99A]/15 text-[#F3EFE7] border-[#C8B99A]/55'
                    : 'border-transparent text-[#A9A39A] hover:bg-[#151515]/65 hover:text-[#F3EFE7]'
                }`}
              >
                <span className="flex items-center gap-2.5">
                  <Icon className={`w-4 h-4 ${active ? 'text-[#C8B99A]' : ''}`} />
                  {item.label}
                </span>
                {item.badge ? (
                  <span className="text-[11px] font-mono font-semibold px-2 py-0.5 rounded-full bg-[#C8B99A] text-[#151515]">
                    {item.badge}
                  </span>
                ) : null}
              </button>
            )
          })}
        </nav>

        <div className="pt-3 border-t border-[#C8B99A]/15">
          <div className="text-[11px] uppercase tracking-wider font-semibold text-[#A9A39A] mb-2 px-1">
            Conversation History
          </div>
          {conversations.length === 0 ? (
            <div className="text-xs text-[#A9A39A]/80 px-1 italic">No conversations yet.</div>
          ) : (
            <div className="space-y-1 max-h-56 overflow-y-auto pr-1">
              {conversations.slice(0, 12).map((c) => {
                const isSelected = c.conversation_id === conversationId && view === 'chat'
                return (
                  <button
                    key={c.conversation_id}
                    type="button"
                    onClick={() => loadConversation(c.conversation_id)}
                    className={`w-full text-left px-3 py-2 rounded-lg text-xs transition-colors truncate border ${
                      isSelected
                        ? 'bg-[#151515] border-[#C8B99A]/55 text-[#F3EFE7] font-semibold'
                        : 'border-transparent text-[#F3EFE7]/75 hover:bg-[#151515]/65 hover:text-[#F3EFE7]'
                    }`}
                    title={c.title}
                  >
                    <div className="truncate">{c.title || c.conversation_id}</div>
                    <div className="text-[10px] text-[#A9A39A] font-mono">
                      {c.conversation_id} · {c.message_count} msgs
                    </div>
                  </button>
                )
              })}
            </div>
          )}
        </div>
      </div>

      <div className="p-4 border-t border-[#C8B99A]/15 bg-[#151515]/85 text-xs">
        <div className="flex items-center justify-between">
          <span className="text-[#A9A39A] flex items-center gap-1.5">
            <Sparkles className="w-3.5 h-3.5 text-[#C8B99A]" />
            Catalogue
          </span>
          <span className="font-mono text-[#F3EFE7]">
            {health ? `${health.catalogue_loaded.toLocaleString()} SKUs` : 'Connecting...'}
          </span>
        </div>
      </div>
    </aside>
  )
}
