import React, { useState, useEffect, useRef, useCallback } from 'react'
import {
  MessageCircle, User, Bot, Settings,
  Mic, Speaker, File, Image, Loader2, X,
  ChevronDown, RefreshCw,
} from 'lucide-react'

// Message role types
type MessageRole = 'user' | 'assistant' | 'system'

// Message content types
type MessageContentText = { type: 'text'; text: string }
type MessageContentImage = { type: 'image'; src: string; caption?: string }
type MessageContentFile = { type: 'file'; name: string; size: string }
type MessageContentAudio = { type: 'audio'; src: string }

interface MessageContent {
  type: 'text' | 'image' | 'file' | 'audio'
  text?: string
  src?: string
  caption?: string
  name?: string
  size?: string
}

// Message interface
interface Message {
  id: string
  role: MessageRole
  content: MessageContent[]
  timestamp: number
  loading?: boolean
}

// Provider info for selector
interface ProviderInfo {
  type: string
  name: string
  status?: 'connected' | 'not_configured' | 'connecting' | 'error'
  models: string[]
}

// Model info for selector
interface ModelInfo {
  id: string
  name: string
  provider: string
}

// Chat state interface
interface ChatState {
  messages: Message[]
  inputValue: string
  attachedFiles: File[]
  isLoading: boolean
  error: string | null
  model: ModelInfo | null
  provider: ProviderInfo | null
  reasoningLevel: 'off' | 'minimal' | 'low' | 'medium' | 'high' | 'xhigh' | 'max'
  systemPrompt: string
  temperature: number
  maxTokens: number
}

// Available models grouped by provider
interface GroupedModels {
  [provider: string]: ModelInfo[]
}

// Reasoning level options
const REASONING_LEVELS = [
  { value: 'off', label: 'Off' },
  { value: 'minimal', label: 'Minimal' },
  { value: 'low', label: 'Low' },
  { value: 'medium', label: 'Medium' },
  { value: 'high', label: 'High' },
  { value: 'xhigh', label: 'XHigh' },
  { value: 'max', label: 'Max' },
]

// Temperature options
const TEMPERATURES = [0, 0.2, 0.5, 0.8, 1.0, 1.5, 2.0]

// Max tokens options
const MAX_TOKENS_OPTIONS = [100, 200, 400, 800, 1600, 3200, 8000]

export function Chat() {
  const [state, setState] = useState<ChatState>(() => ({
    messages: [],
    inputValue: '',
    attachedFiles: [],
    isLoading: false,
    error: null,
    model: null,
    provider: null,
    reasoningLevel: 'medium',
    systemPrompt: '',
    temperature: 0.7,
    maxTokens: 1000,
  }))

  const [providers, setProviders] = useState<ProviderInfo[]>([])
  const [groupedModels, setGroupedModels] = useState<GroupedModels>({})
  const [refreshKey, setRefreshKey] = useState(0)

  // Load providers and models from API
  useEffect(() => {
    loadProvidersAndModels()
  }, [])

  useEffect(() => {
    // Re-fetch on refresh key change
    loadProvidersAndModels()
  }, [refreshKey])

  async function loadProvidersAndModels() {
    setState(prev => ({ ...prev, isLoading: true }))
    try {
      // Fetch providers
      const providersResp = await fetch('/api/providers')
      const providersData = await providersResp.json()
      const allProviders = providersData.providers || []

      const fetchedProviders: ProviderInfo[] = []

      for (const p of allProviders) {
        const type = p.type || 'custom'
        const config: ProviderInfo = {
          type,
          name: p.name,
          status: p.status,
          models: p.models || [],
        }
        fetchedProviders.push(config)
      }

      setProviders(fetchedProviders)

      // Fetch model catalog
      const catalogResp = await fetch('/api/models/catalog')
      const catalogData = await catalogResp.json()
      const catalog = catalogData.catalog || {}

      // Group models by provider
      const grouped: GroupedModels = {}
      for (const [modelId, info] of Object.entries(catalog)) {
        const provider = info.provider_type || 'custom'
        if (!grouped[provider]) {
          grouped[provider] = []
        }
        grouped[provider].push({
          id: modelId,
          name: modelId,
          provider,
        })
      }

      // Sort models by name within each provider
      for (const provider in grouped) {
        grouped[provider].sort((a, b) => a.name.localeCompare(b.name))
      }

      setGroupedModels(grouped)
    } catch (e) {
      console.error('Failed to load providers and models:', e)
      setState(prev => ({ ...prev, error: 'Failed to load providers and models' }))
    } finally {
      setState(prev => ({ ...prev, isLoading: false }))
    }
  }

  // Send message to API
  async function sendMessage() {
    const { inputValue, attachedFiles, model, provider, reasoningLevel, systemPrompt, temperature, maxTokens } = state

    if (!inputValue.trim() && attachedFiles.length === 0) return

    // Create user message
    const userMessage: Message = {
      id: Date.now().toString(),
      role: 'user',
      content: [{ type: 'text', text: inputValue }],
      timestamp: Date.now(),
    }

    // Add user message to state
    setState(prev => ({
      ...prev,
      messages: [...prev.messages, userMessage],
      inputValue: '',
      attachedFiles: [],
    }))

    // Prepare form data for API
    const formData = new FormData()
    formData.append('text', inputValue)
    formData.append('model', model?.id || '')
    formData.append('provider', provider?.name || '')
    formData.append('reasoning_level', reasoningLevel)
    formData.append('system_prompt', systemPrompt)
    formData.append('temperature', temperature.toString())
    formData.append('max_tokens', maxTokens.toString())

    // Append files if any
    for (const file of attachedFiles) {
      formData.append('files', file)
    }

    setState(prev => ({ ...prev, isLoading: true, error: null }))

    try {
      const resp = await fetch('/api/chat/completions', {
        method: 'POST',
        body: formData,
      })

      if (!resp.ok) {
        const errData = await resp.json().catch(() => ({}))
        throw new Error(errData.error || `HTTP ${resp.status}`)
      }

      // Handle SSE streaming response
      const reader = resp.body?.getReader()
      if (!reader) {
        // Non-streaming response
        const result = await resp.json()
        addAssistantMessage(result?.response || 'No response', {
          model: model?.id,
          provider: provider?.name,
        })
        return
      }

      // Stream response
      const chunks: string[] = []
      let done = false
      while (!done) {
        const { value, done: doneReading } = await reader.read()
        done = doneReading
        if (value) {
          chunks.push(...new TextDecoder().decode(value).split('\\n\\n'))
        }
      }

      // Parse SSE messages
      const fullText = chunks.join('')
      const sseMessages = fullText
        .split('\\n\\n')
        .filter(line => line.startsWith('data:'))

      let accumulatedResponse = ''
      for (const sse of sseMessages) {
        const data = sse.replace('data: ', '').trim()
        if (data === '[DONE]') {
          addAssistantMessage(accumulatedResponse, {
            model: model?.id,
            provider: provider?.name,
          })
          break
        }
        try {
          const parsed = JSON.parse(data)
          if (parsed.type === 'text') {
            accumulatedResponse += parsed.text || ''
          } else if (parsed.type === 'final') {
            addAssistantMessage(accumulatedResponse, {
              model: model?.id,
              provider: provider?.name,
            })
            break
          }
        } catch (e) {
          // Ignore parse errors, continue
        }
      }

      if (!sseMessages.some(m => m.includes('[DONE]'))) {
        // No [DONE] marker received yet, add what we have
        addAssistantMessage(accumulatedResponse, {
          model: model?.id,
          provider: provider?.name,
        })
      }

    } catch (e) {
      console.error('Failed to send message:', e)
      setState(prev => ({
        ...prev,
        error: e instanceof Error ? e.message : 'Failed to send message',
        isLoading: false,
      }))
      // Add error message
      addAssistantMessage(`Error: ${e instanceof Error ? e.message : 'Unknown error'}`, {
        role: 'assistant',
        isError: true,
      })
    }
  }

  function addAssistantMessage(text: string, metadata: { model?: string; provider?: string; isError?: boolean } = {}) {
    const msg: Message = {
      id: Date.now().toString(),
      role: 'assistant',
      content: [{ type: 'text', text }],
      timestamp: Date.now(),
    }

    if (metadata.isError) {
      setState(prev => ({
        ...prev,
        messages: [...prev.messages, { ...msg, role: 'system' }],
      }))
    } else {
      setState(prev => ({
        ...prev,
        messages: [...prev.messages, msg],
      }))
    }
  }

  // Handle file input change
  const onFileChange = useCallback((e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files || [])
    if (files.length > 0) {
      setState(prev => ({
        ...prev,
        attachedFiles: [...prev.attachedFiles, ...files],
      }))
    }
    // Reset input to allow same file selection
    e.target.value = ''
  }, [])

  // Remove attached file
  const removeAttachedFile = useCallback((fileId: string) => {
    setState(prev => ({
      ...prev,
      attachedFiles: prev.attachedFiles.filter(f => f.uid !== fileId),
    }))
  }, [])

  // Select model
  const onSelectModel = useCallback((model: ModelInfo) => {
    setState(prev => ({
      ...prev,
      model,
    }))
  }, [])

  // Change provider
  const onChangeProvider = useCallback((provider: ProviderInfo) => {
    setState(prev => ({
      ...prev,
      provider,
    }))
  }, [])

  // Change reasoning level
  const onChangeReasoningLevel = useCallback((level: string) => {
    setState(prev => ({
      ...prev,
      reasoningLevel: level as 'off' | 'minimal' | 'low' | 'medium' | 'high' | 'xhigh' | 'max',
    }))
  }, [])

  // Change system prompt
  const onChangeSystemPrompt = useCallback((prompt: string) => {
    setState(prev => ({
      ...prev,
      systemPrompt: prompt,
    }))
  }, [])

  // Change temperature
  const onChangeTemperature = useCallback((temp: number) => {
    setState(prev => ({
      ...prev,
      temperature: temp,
    }))
  }, [])

  // Change max tokens
  const onChangeMaxTokens = useCallback((tokens: number) => {
    setState(prev => ({
      ...prev,
      maxTokens: tokens,
    }))
  }, [])

  return (
    <div className="min-h-screen bg-gray-950 text-gray-100">
      {/* Header */}
      <header className="border-b border-gray-700 bg-gray-900/80 backdrop-blur-sm sticky top-0 z-10">
        <div className="max-w-7xl mx-auto px-6 py-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <MessageCircle className="h-6 w-6 text-teal-400" />
              <h1 className="text-2xl font-bold">
                Chat
              </h1>
            </div>

            <div className="flex items-center gap-2">
              {/* Model Selector */}
              <div
                onClick={() => setState(prev => ({ ...prev, model: prev.model ? null : findFirstAvailableModel() }))}
                className="relative cursor-pointer select-none"
              >
                <span
                  className={`inline-flex items-center rounded-full bg-gray-800 px-3 py-1.5 text-sm text-gray-300 ${state.model ? 'border-2 border-blue-500' : ''}`}
                >
                  {state.model
                    ? `${state.model.name.split(' ')[0]}...`
                    : `<span className="text-gray-500">Select model</span>`}
                  <ChevronDown className="ml-2 h-4 w-4 text-gray-400" />
                </span>
              </div>

              {/* Provider status */}
              {state.provider && (
                <span
                  className={`inline-flex items-center rounded-full bg-gray-800 px-3 py-1.5 text-sm text-gray-300 ${state.provider.status === 'connected' ? 'border-2 border-green-500' : state.provider.status === 'error' ? 'border-2 border-red-500' : 'border-2 border-yellow-500'}`}
                >
                  {state.provider.name}
                  {state.provider.status && (
                    <span
                      className={`ml-1 text-xs ${state.provider.status === 'connected' ? 'text-green-400' : state.provider.status === 'error' ? 'text-red-400' : 'text-yellow-400'}`}
                    >
                      {state.provider.status}
                    </span>
                  )}
                </span>
              )}

              {/* Reasoning level selector */}
              <select
                onChange={(e) => onChangeReasoningLevel(e.target.value)}
                className="ml-2 bg-gray-800 text-gray-100 border border-gray-600 rounded px-2 py-1 text-sm focus:outline-none focus:border-blue-500"
              >
                {REASONING_LEVELS.map((level) => (
                  <option
                    key={level.value}
                    value={level.value}
                    selected={state.reasoningLevel === level.value}
                  >
                    {level.label}
                  </option>
                ))}
              </select>

              {/* Temperature selector */}
              <select
                onChange={(e) => onChangeTemperature(parseFloat(e.target.value))}
                className="ml-2 bg-gray-800 text-gray-100 border border-gray-600 rounded px-2 py-1 text-sm focus:outline-none focus:border-blue-500"
              >
                {TEMPERATURES.map((temp) => (
                  <option key={temp} value={temp.toString()}>
                    {temp}
                  </option>
                ))}
              </select>

              {/* Max tokens selector */}
              <select
                onChange={(e) => onChangeMaxTokens(parseInt(e.target.value))}
                className="ml-2 bg-gray-800 text-gray-100 border border-gray-600 rounded px-2 py-1 text-sm focus:outline-none focus:border-blue-500"
              >
                {MAX_TOKENS_OPTIONS.map((tokens) => (
                  <option key={tokens} value={tokens.toString()}>
                    {tokens}
                  </option>
                ))}
              </select>

              {/* System prompt editor */}
              <input
                placeholder="System prompt (optional)"
                value={state.systemPrompt}
                onChange={(e) => onChangeSystemPrompt(e.target.value)}
                className="ml-2 flex-1 bg-gray-800 text-gray-100 border border-gray-600 rounded px-2 py-2 text-sm focus:outline-none focus:border-blue-500"
                rows={2}
              />

              {/* Refresh button */}
              <RefreshCw
                onClick={() => setRefreshKey(prev => prev + 1)}
                className="h-5 w-5 text-gray-400 hover:text-blue-500 transition-colors"
              />
            </div>
          </div>
        </div>
      </header>

      {/* Conversation pane */}
      <main className="max-w-7xl mx-auto p-6">
        {/* Messages area */}
        <div className="h-[calc(100vh-300px)] overflow-y-auto space-y-4 pb-4">
          {state.messages.map((msg) => renderMessage(msg))}

          {state.isLoading && state.messages.length > 0 && (
            <div className="flex items-baseline justify-center">
              <Loader2 className="h-5 w-5 animate-spin mr-2" />
              <span className="text-gray-500">Thinking...</span>
            </div>
          )}
        </div>

        {/* No messages yet */}
        {state.messages.length === 0 && !state.isLoading && (
          <div className="p-8 text-center text-gray-500">
            <MessageCircle className="h-12 w-12 mx-auto mb-4 opacity-50" />
            <p>Start a conversation by typing a message below</p>
          </div>
        )}
      </main>

      {/* Input area */}
      <div className="border-t border-gray-700 bg-gray-950/80 backdrop-blur-sm p-4">
        <div className="max-w-7xl mx-auto grid grid-cols-1 gap-3 md:grid-cols-5 lg:grid-cols-8">
          {/* File/image attachment area */}
          <div
            className={`flex items-center gap-2 ${state.attachedFiles.length > 0 ? 'border-2 border-blue-500 rounded' : 'opacity-50'}`}
            onClick={() => document.getElementById('file-input')?.click()}
          >
            {state.attachedFiles.length > 0 && (
              <div className="flex items-center gap-2">
                <span className="text-xs text-gray-400">
                  {state.attachedFiles.length} attached{(state.attachedFiles.length > 1 ? ' files' : '')}
                </span>
                <X className="h-4 w-4 text-gray-400 cursor-pointer" onClick={() => setState(prev => ({ ...prev, attachedFiles: [] }))} />
              </div>
            )}
            <div
              className="flex-shrink-0 h-8 w-8 bg-gray-800 rounded-lg border border-gray-600 hover:border-blue-500 transition-colors cursor-pointer"
              id="file-input-style"
            >
              <svg
                className="h-4 w-4 text-gray-400"
                viewBox="0 0 24 24"
                fill="currentColor"
              >
                <path d="M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4M10 7a2 2 0 00-2 2H4a2 2 0 00-2 2v4a2 2 0 002 2h4a2 2 0 002-2v-4a2 2 0 00-2-2zm0 4a4 4 0 00-4-4H4a4 4 0 00-4 4v4a4 4 0 004 4h4a4 4 0 004-4v-4M6.2 30a8 8 0 11-12.37 0l1.55-2.07-1.06-1.82.01-.08a4 4 0 00-3.15-1.61l-.74-.35a4 4 0 003.06-3.06l.35.74a4 4 0 001.61 3.15l1.82 1.06-2.07 1.55z" />
              </svg>
              <input
                type="file"
                id="file-input"
                accept="image/*,video/*,audio/*,.pdf,.doc,.docx,.jpg,.png"
                className="absolute inset-0 w-full h-full cursor-pointer opacity-0"
                onChange={onFileChange}
              />
            </div>
          </div>

          {/* Model selector dropdown (compact) */}
          <div
            onClick={() => setState(prev => ({ ...prev, showModelDropdown: !prev.showModelDropdown }))}
            className={`flex items-center gap-2 ${state.showModelDropdown ? 'border-b-2 border-blue-600' : ''} relative cursor-pointer select-none`}
          >
            <span
              className={`inline-flex items-center rounded-full bg-gray-800 px-2 py-1.5 text-sm text-gray-300 ${state.model ? 'border-2 border-blue-500' : ''}`}
            >
              {state.model
                ? `${state.model.name.split(' ')[0]}...`
                : 'Model'}
              <ChevronDown className="h-3 w-3 text-gray-400 rotate-180" />
            </span>
            {state.showModelDropdown && (
              <div
                className="absolute right-0 mt-2 w-64 bg-gray-800 rounded-lg border border-gray-600 p-4 shadow-lg z-50"
                style={{ maxHeight: '200px', overflowY: 'auto' }}
              >
                <h3 className="text-xs font-medium text-gray-400 mb-3">Models</h3>
                {Object.entries(groupedModels).length > 0 ? (
                  <div className="space-y-1 text-xs">
                    {Object.entries(groupedModels).map(([provider, models]) => (
                      <div key={provider} className="text-gray-400 border-t border-gray-700 pt-2">
                        <span className="font-medium">{provider}</span>
                        {models.map((m) => (
                          <button
                            key={m.id}
                            onClick={() => onSelectModel(m)}
                            className={`block w-full text-left px-2 py-1 rounded ${state.model?.id === m.id ? 'bg-blue-500 text-white' : 'text-gray-300 hover:text-white'} cursor-pointer`}
                          >
                            {m.name}
                          </button>
                        ))}
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-gray-500">No models loaded</p>
                )}
              </div>
            )}
          </div>

          {/* Input container */}
          <div className="flex gap-2 w-full">
            {/* Text input */}
            <textarea
              placeholder="Type a message..."
              value={state.inputValue}
              onChange={(e) => setState(prev => ({ ...prev, inputValue: e.target.value }))}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault()
                  sendMessage()
                }
              }}
              className="flex-1 bg-gray-800 text-gray-100 border border-gray-600 rounded-lg px-3 py-2 resize-none focus:outline-none focus:border-blue-500 text-sm"
              rows={1}
              maxRows={3}
            />

            {/* Send button */}
            <button
              onClick={sendMessage}
              disabled={state.isLoading || !state.inputValue.trim() && state.attachedFiles.length === 0}
              className="bg-blue-600 text-white px-4 py-2 rounded hover:bg-blue-500 text-sm transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {state.isLoading ? (
                <Loader2 className="inline mr-1 h-4 w-4 animate-spin" />
              ) : (
                <svg
                  className="h-4 w-4"
                  viewBox="0 0 24 24"
                  fill="currentColor"
                >
                  <path d="M2.25 12l8.954 8.171a.75.75 0 00.66-1.213l-1.5-2.725L2.25 12ZM6 12a6 6 0 100-12 6 6 0 000 12Z" />
                </svg>
              )}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}

// Render individual message
function renderMessage(msg: Message) {
  const role = msg.role
  const isUser = role === 'user'
  const isAssistant = role === 'assistant'
  const isSystem = role === 'system'

  // Extract text content
  const textContents = msg.content
    .filter(c => c.type === 'text')
    .map(c => c.text)
    .join(' ')

  // Extract image content
  const imageContents = msg.content
    .filter(c => c.type === 'image')

  // Extract file content
  const fileContents = msg.content
    .filter(c => c.type === 'file')

  // Extract audio content
  const audioContents = msg.content
    .filter(c => c.type === 'audio')

  const messageClassName = `
    flex ${isUser ? 'items-end' : 'items-start'} w-full max-w-[80%] ${isUser ? 'self-end' : 'self-start'}
  `

  const bubbleClassName = `
    px-4 py-3 rounded-lg text-sm ${isUser ? 'bg-blue-600 text-white' : 'bg-gray-800 text-gray-100'}
    ${isUser ? 'self-end' : 'self-start'} overflow-hidden
  `

  const avatarClassName = `
    h-6 w-6 rounded-full ${isUser ? 'bg-blue-500 text-white' : 'bg-gray-700 text-gray-300'}
  `

  return (
    <div
      key={msg.id}
      className={messageClassName}
    >
      {/* Avatar */}
      <div className="h-8 w-8 rounded-lg flex-shrink-0 flex items-center justify-center mb-2 {isUser ? 'text-white' : 'text-gray-300'}">
        {isUser ? <User className="h-4 w-4" /> : <Assistant className="h-4 w-4" />}
      </div>

      {/* Message content */}
      <div className={bubbleClassName}>
        {isSystem && (
          <div className="text-xs text-gray-400 mb-2">
            System message
          </div>
        )}

        {/* Text content */}
        {isUser ? (
          <p className="break-keep whitespace-pre-wrap">{textContents}</p>
        ) : (
          <>
            {/* Model info if available */}
            {msg.content.some(c => c.type === 'text' && c.text?.includes('```')) && (
              <p className="text-xs text-gray-500 opacity-80 mb-1">
                Code block detected
              </p>
            )}

            <p className="break-keep whitespace-pre-wrap">{textContents}</p>

            {/* Image attachments */}
            {imageContents.length > 0 && (
              <div className="mt-3">
                {imageContents.map((img, i) => (
                  <img
                    key={i}
                    src={img.src}
                    alt={img.caption || 'Attached image'}
                    className="mt-2 max-w-full rounded-lg border border-gray-600"
                  />
                ))}
              </div>
            )}

            {/* File attachments */}
            {fileContents.length > 0 && (
              <div className="mt-3 text-xs text-gray-500">
                {fileContents.map((f, i) => (
                  <span key={i}>
                    {f.name} ({f.size})
                  </span>
                ))}
              </div>
            )}

            {/* Audio attachments */}
            {audioContents.length > 0 && (
              <div className="mt-3">
                {audioContents.map((aud, i) => (
                  <audio
                    key={i}
                    src={aud.src}
                    controls
                    className="w-full"
                  />
                ))}
              </div>
            )}
          </>
        )}
      </div>

      {/* Timestamp */}
      <div className="text-xs text-gray-500 mt-1 flex justify-end {isUser ? 'w-full' : ''}">
        {new Date(msg.timestamp).toLocaleTimeString()}
      </div>
    </div>
  )
}

// Find first available model
function findFirstAvailableModel(): ModelInfo | null {
  const modelKeys = Object.keys(groupedModels).flatMap(
    provider => groupedModels[provider]
  )
  return modelKeys.length > 0 ? modelKeys[0] : null
}