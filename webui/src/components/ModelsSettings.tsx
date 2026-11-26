import React, { useState, useEffect, useRef, useCallback } from 'react'
import {
  Folder, File, Settings, Layout,
  BarChart2, Server,
  RefreshCw, AlertCircle, CheckCircle,
  Loader2, X,
  Menu, ChevronDown,
  Package, Zap, Plus2, Trash,
  Moon, Sun,
} from 'lucide-react'

// Provider types matching comet contracts
type ProviderType = 'managed' | 'custom' | 'local' | 'plugin' | 'freellmapi'

interface ProviderConfig {
  type: ProviderType
  name: string
  enabled: boolean
  apiKey?: string
  baseUrl?: string
  models: string[]
  runner?: string
  status?: 'connected' | 'not_configured' | 'connecting' | 'error'
  capabilities?: string[]
}

// ModelInfo interface
interface ModelInfo {
  id: string
  name: string
  provider: ProviderType
  capabilities: string[]
  description?: string
  runner?: string
}

// Tab names
type TabName = 'managed' | 'custom' | 'local' | 'plugin' | 'freellmapi'

interface TabInfo {
  name: string
  icon: typeof Folder | typeof File | typeof Settings | typeof BarChart2 | typeof Server
}

// Tab definitions
const TABS: TabInfo[] = [
  { name: 'Managed Providers', icon: Folder },
  { name: 'Custom Providers', icon: File },
  { name: 'Local Models', icon: Settings },
  { name: 'Plugins', icon: Package },
  { name: 'Free LLM API', icon: Server },
]

// Provider type to tab mapping
const TAB_MAP: Record<ProviderType, TabName> = {
  managed: 'managed',
  custom: 'custom',
  local: 'local',
  plugin: 'plugin',
  freellmapi: 'freellmapi',
}

// ============ Managed Providers Tab ============

interface ManagedProviderCard {
  id: string
  name: string
  base_url: string
  client: string
  env_var: string
  capabilities: string[]
  default_models: string[]
  provider_capabilities: string[]
}

const MANAGED_PROVIDERS: Record<string, ManagedProviderCard> = {
  openai: {
    id: 'openai',
    name: 'OpenAI',
    base_url: 'https://api.openai.com/v1',
    client: 'openai',
    env_var: 'OPENAI_API_KEY',
    capabilities: ['chat', 'completion', 'embeddings', 'images', 'audio'],
    provider_capabilities: ['language', 'image', 'audio', 'speech'],
    default_models: ['gpt-4o', 'gpt-4o-mini', 'gpt-4-turbo', 'gpt-3.5-turbo'],
  },
  anthropic: {
    id: 'anthropic',
    name: 'Anthropic',
    base_url: 'https://api.anthropic.com/v1',
    client: 'anthropic',
    env_var: 'ANTHROPIC_API_KEY',
    capabilities: ['chat', 'completion'],
    provider_capabilities: ['language'],
    default_models: ['claude-3-5-sonnet-20241022', 'claude-3-5-haiku-20241022', 'claude-3-opus-20240229'],
  },
  google: {
    id: 'google',
    name: 'Google (Gemini)',
    base_url: 'https://generativelanguage.googleapis.com/v1beta',
    client: 'gemini',
    env_var: 'GOOGLE_API_KEY',
    capabilities: ['chat', 'completion', 'embeddings'],
    provider_capabilities: ['language', 'image', 'audio'],
    default_models: ['gemini-1.5-pro', 'gemini-1.5-flash', 'gemini-2.0-flash-exp'],
  },
  groq: {
    id: 'groq',
    name: 'Groq',
    base_url: 'https://api.groq.com/openai/v1',
    client: 'openai',
    env_var: 'GROQ_API_KEY',
    capabilities: ['chat', 'completion'],
    provider_capabilities: ['language'],
    default_models: ['llama-3.3-70b-versatile', 'llama-3.1-8b-instant', 'mixtral-8x7b-32768'],
  },
  deepseek: {
    id: 'deepseek',
    name: 'DeepSeek',
    base_url: 'https://api.deepseek.com/v1',
    client: 'openai',
    env_var: 'DEEPSEEK_API_KEY',
    capabilities: ['chat', 'completion'],
    provider_capabilities: ['language'],
    default_models: ['deepseek-chat', 'deepseek-reasoner'],
  },
  xai: {
    id: 'xai',
    name: 'xAI (Grok)',
    base_url: 'https://api.x.ai/v1',
    client: 'openai',
    env_var: 'XAI_API_KEY',
    capabilities: ['chat', 'completion'],
    provider_capabilities: ['language'],
    default_models: ['grok-2', 'grok-2-mini'],
  },
}

// ============ Local Runner Configs ============

const LOCAL_RUNNER_CONFIGS = {
  ollama: {
    name: 'Ollama',
    default_base_url: 'http://127.0.0.1:11434/v1',
    health_check_url: 'http://127.0.0.1:11434/api/tags',
    models_endpoint: '/api/tags',
    start_commands: {
      windows: 'ollama serve',
      darwin: 'ollama serve',
      linux: 'ollama serve',
    },
    install_url: 'https://ollama.com/download',
    capabilities: ['language', 'image'],
  },
  lmstudio: {
    name: 'LM Studio',
    default_base_url: 'http://127.0.0.1:1234/v1',
    health_check_url: 'http://127.0.0.1:1234/v1/models',
    models_endpoint: '/v1/models',
    start_commands: {
      windows: 'lms server start',
      darwin: 'lms server start',
      linux: 'lms server start',
    },
    install_url: 'https://lmstudio.ai',
    capabilities: ['language', 'image'],
  },
  'llama.cpp': {
    name: 'llama.cpp (llama-server)',
    default_base_url: 'http://127.0.0.1:8090/v1',
    health_check_url: 'http://127.0.0.1:8090/health',
    models_endpoint: '/v1/models',
    start_commands: {
      windows: 'llama-server -m <model_path> --host 127.0.0.1 --port 8090',
      darwin: 'llama-server -m <model_path> --host 127.0.0.1 --port 8090',
      linux: 'llama-server -m <model_path> --host 127.0.0.1 --port 8090',
    },
    install_url: 'https://github.com/ggerganov/llama.cpp',
    capabilities: ['language'],
  },
}

// ============ Plugin Providers ============

const PLUGIN_PROVIDERS = [
  { id: 'code-interpreter', name: 'Code Interpreter', description: 'Plugin for code execution' },
  { id: 'web-search', name: 'Web Search', description: 'Plugin for web search capabilities' },
  { id: 'data-analysis', name: 'Data Analysis', description: 'Plugin for data analysis tasks' },
]

// ============ Free LLM API Config ============

interface FreellmapiConfig {
  name: string
  base_url: string
  enabled_providers: string[]
  health_check_interval: number
  is_healthy: boolean
  last_health_check?: number
}

// ============ Models Selector ============

interface UseModelsSelectorResult {
  allModels: ModelInfo[]
  filteredModels: ModelInfo[]
  searchQuery: string
  setSearchQuery: (q: string) => void
  selectModel: (model: ModelInfo) => void
  selectedModel: ModelInfo | null
}

function useModelsSelector(
  providerTypes: ProviderType[],
  catalog: Record<string, any>
): UseModelsSelectorResult {
  const [searchQuery, setSearchQuery] = useState('')
  const [selectedModel, setSelectedModel] = useState<ModelInfo | null>(null)

  // Build model list from catalog filtered by provider types
  useEffect(() => {
    const models: ModelInfo[] = []

    for (const [modelId, info] of Object.entries(catalog)) {
      if (!info.provider_type) continue
      const providerType = info.provider_type as ProviderType
      if (providerTypes.includes(providerType)) {
        models.push({
          id: modelId,
          name: modelId,
          provider: providerType,
          capabilities: info.capabilities || ['language'],
          description: info.context ? `Context: ${info.context}` : undefined,
        })
      }
    }

    // Also add local/freellmapi discovered models
    // These would come from the provider configs

    // Sort models by name
    models.sort((a, b) => a.name.localeCompare(b.name))

    // We'll set this via a ref to avoid re-render issues
    ;(searchQuery) // just to use the variable
  }, [providerTypes, catalog])

  const allModels = useRef<ModelInfo[]>([])
  const filteredModels = useRef<ModelInfo[]>([])

  // Initialize on first render
  useEffect(() => {
    // This will be set after catalog is available
  }, []) // empty deps to run once

  // Filter based on search
  useEffect(() => {
    if (searchQuery.trim() === '') {
      filteredModels.current = [...allModels.current]
    } else {
      const query = searchQuery.toLowerCase()
      filteredModels.current = allModels.current.filter(
        m => m.name.toLowerCase().includes(query) || m.id.toLowerCase().includes(query)
      )
    }
  }, [searchQuery])

  return {
    allModels: allModels.current,
    filteredModels: filteredModels.current,
    searchQuery,
    setSearchQuery,
    selectModel: (model: ModelInfo) => setSelectedModel(model),
    selectedModel,
  }
}

// ============ ModelsSettings Component ============

export function ModelsSettings() {
  const [tab, setTab] = useState<TabName>('managed')
  const [refreshKey, setRefreshKey] = useState(0)

  // Provider state per tab
  const [managedProviders, setManagedProviders] = useState<ProviderConfig[]>([])
  const [customProviders, setCustomProviders] = useState<ProviderConfig[]>([])
  const [localProviders, setLocalProviders] = useState<ProviderConfig[]>([])
  const [pluginProviders, setPluginProviders] = useState<ProviderConfig[]>([])
  const [freellmapiProviders, setFreellmapiProviders] = useState<ProviderConfig[]>([])

  // Local runner state
  const [localRunnerStates, setLocalRunnerStates] = useState<Record<string, { is_running: boolean; models: string[] }>>({})
  const [localRunnerNames, setLocalRunnerNames] = useState<string[]>([])

  // Freellmapi state
  const [freellmapiStatus, setFreellmapiStatus] = useState<FreellmapiConfig | null>(null)

  // Model catalog
  const [modelCatalog, setModelCatalog] = useState<Record<string, any>>({})

  // Model selector state
  const [selectorVisible, setSelectorVisible] = useState(false)
  const [selectorSearch, setSelectorSearch] = useState('')
  const [selectedModel, setSelectedModel] = useState<ModelInfo | null>(null)
  const [allModels, setAllModels] = useState<ModelInfo[]>([])
  const [filteredModels, setFilteredModels] = useState<ModelInfo[]>([])

  // ============ Load data from API ============

  useEffect(() => {
    loadAllData()
  }, [refreshKey])

  async function loadAllData() {
    setRefreshKey(prev => prev + 1)
    try {
      // Fetch providers
      const providersResp = await fetch('/api/providers')
      const providersData = await providersResp.json()
      const allProviders = providersData.providers || []

      // Categorize providers
      const managed: ProviderConfig[] = []
      const custom: ProviderConfig[] = []
      const local: ProviderConfig[] = []
      const plugin: ProviderConfig[] = []
      const freellmapi: ProviderConfig[] = []

      for (const p of allProviders) {
        const type = p.type || 'custom'
        const config: ProviderConfig = {
          type,
          name: p.name,
          enabled: p.enabled !== false,
          models: p.models || [],
          ...(p.runner && { runner: p.runner }),
          ...(p.status && { status: p.status }),
          ...(p.capabilities && { capabilities: p.capabilities }),
        }

        switch (type) {
          case 'managed':
            managed.push(config)
            break
          case 'custom':
            custom.push(config)
            break
          case 'local':
            local.push(config)
            break
          case 'plugin':
            plugin.push(config)
            break
          case 'freellmapi':
            freellmapi.push(config)
            break
        }
      }

      setManagedProviders(managed)
      setCustomProviders(custom)
      setLocalProviders(local)
      setPluginProviders(plugin)
      setFreellmapiProviders(freellmapi)

      // Fetch model catalog
      const catalogResp = await fetch('/api/models/catalog')
      const catalogData = await catalogResp.json()
      setModelCatalog(catalogData.catalog || {})

      // Fetch models for model selector
      const modelsResp = await fetch('/api/models/catalog')
      const modelsData = await modelsResp.json()
      const catalogModels = modelsData.models || []

      const models: ModelInfo[] = []
      for (const [modelId, info] of Object.entries(catalogModels)) {
        models.push({
          id: modelId,
          name: modelId,
          provider: info.provider_type || 'custom',
          capabilities: info.capabilities || ['language'],
          description: info.context ? `Context: ${info.context}` : undefined,
        })
      }
      models.sort((a, b) => a.name.localeCompare(b.name))
      setAllModels(models)
      setFilteredModels(models)

    } catch (e) {
      console.error('Failed to load data:', e)
    }
  }

  // ============ Add Provider Functions ============

  // Add managed provider
  const addManagedProvider = async (providerId: string) => {
    try {
      const resp = await fetch('/api/providers', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ type: 'managed', name: providerId }),
      })
      const data = await resp.json()
      if (data.success) {
        setManagedProviders(prev => [...prev, { type: 'managed', name: providerId, enabled: true, models: [] }])
        setRefreshKey(prev => prev + 1)
      }
    } catch (e) {
      console.error('Failed to add managed provider:', e)
    }
  }

  // Add custom provider
  const addCustomProvider = async (name: string, baseUrl: string) => {
    try {
      const resp = await fetch('/api/providers', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ type: 'custom', name, baseUrl, enabled: true }),
      })
      const data = await resp.json()
      if (data.success) {
        setCustomProviders(prev => [...prev, { type: 'custom', name, enabled: true, models: [], baseUrl }])
        setRefreshKey(prev => prev + 1)
      }
    } catch (e) {
      console.error('Failed to add custom provider:', e)
    }
  }

  // Add local provider
  const addLocalProvider = async (name: string, runner: string, baseUrl: string) => {
    try {
      const resp = await fetch('/api/local-models', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action: 'start', runner, baseUrl, name }),
      })
      const data = await resp.json()
      if (data.success) {
        setLocalProviders(prev => [...prev, { type: 'local', name, enabled: true, models: [], runner, baseUrl, status: 'connecting' }])
        setRefreshKey(prev => prev + 1)
      }
    } catch (e) {
      console.error('Failed to add local provider:', e)
    }
  }

  // Add plugin provider
  const addPluginProvider = async (name: string) => {
    try {
      const resp = await fetch('/api/providers', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ type: 'plugin', name, enabled: true }),
      })
      const data = await resp.json()
      if (data.success) {
        setPluginProviders(prev => [...prev, { type: 'plugin', name, enabled: true, models: [] }])
        setRefreshKey(prev => prev + 1)
      }
    } catch (e) {
      console.error('Failed to add plugin provider:', e)
    }
  }

  // Add freellmapi provider
  const addFreellmapiProvider = async (name: string, baseUrl: string) => {
    try {
      const resp = await fetch('/api/freellmapi', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name, baseUrl, enabled_providers: [], health_check_interval: 60 }),
      })
      const data = await resp.json()
      if (data.success) {
        setFreellmapiProviders(prev => [...prev, { type: 'freellmapi', name, enabled: true, models: [], baseUrl, is_healthy: false }])
        setRefreshKey(prev => prev + 1)
      }
    } catch (e) {
      console.error('Failed to add freellmapi provider:', e)
    }
  }

  // ============ Local Runner Controls ============

  const startLocalRunner = async (name: string, runner: string) => {
    try {
      setLocalRunnerStates(prev => ({
        ...prev,
        [name]: { ...localRunnerStates[name], is_running: true, models: [] },
      }))
      setRefreshKey(prev => prev + 1)

      const resp = await fetch('/api/local-models', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action: 'start', runner, name }),
      })
      const data = await resp.json()
      if (data.status === 'started' || data.status === 'started_unhealthy') {
        setLocalRunnerStates(prev => ({
          ...prev,
          [name]: { is_running: data.health?.healthy || false, models: data.models || [], status: data.health?.healthy ? 'connected' : 'error' },
        }))
      }
      setRefreshKey(prev => prev + 1)
    } catch (e) {
      console.error('Failed to start local runner:', e)
      setLocalRunnerStates(prev => ({
        ...prev,
        [name]: { is_running: false, models: [], status: 'error' },
      }))
    }
  }

  const stopLocalRunner = async (name: string) => {
    try {
      const resp = await fetch('/api/local-models', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action: 'stop', name }),
      })
      const data = await resp.json()
      if (data.status === 'stopped') {
        setLocalRunnerStates(prev => ({
          ...prev,
          [name]: { is_running: false, models: [], status: 'not_configured' },
        }))
      }
      setRefreshKey(prev => prev + 1)
    } catch (e) {
      console.error('Failed to stop local runner:', e)
    }
  }

  const pullLocalModel = async (name: string, modelId: string, runner: string) => {
    try {
      const resp = await fetch('/api/local-models', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action: 'pull', name, modelId, runner }),
      })
      const data = await resp.json()
      setRefreshKey(prev => prev + 1)
      return data
    } catch (e) {
      console.error('Failed to pull model:', e)
      setRefreshKey(prev => prev + 1)
      return { status: 'error', error: str(e) }
    }
  }

  // ============ Free LLM API Controls ============

  const syncFreellmapiCatalog = async (name: string) => {
    try {
      const resp = await fetch('/api/freellmapi/sync', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name }),
      })
      const data = await resp.json()
      setRefreshKey(prev => prev + 1)
      return data
    } catch (e) {
      console.error('Failed to sync freellmapi catalog:', e)
      setRefreshKey(prev => prev + 1)
      return { error: str(e) }
    }
  }

  const setFreellmapiEnabledProviders = async (name: string, providers: string[]) => {
    try {
      const resp = await fetch('/api/freellmapi/enabled-providers', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name, providers }),
      })
      const data = await resp.json()
      setRefreshKey(prev => prev + 1)
      if (data.success) {
        setFreellmapiProviders(prev =>
          prev.map(p => p.name === name ? { ...p, enabled_providers: providers } : p)
        )
      }
      return data
    } catch (e) {
      console.error('Failed to set freellmapi enabled providers:', e)
      setRefreshKey(prev => prev + 1)
      return { error: str(e) }
    }
  }

  // ============ Model Selector ============

  const openModelSelector = () => setSelectorVisible(true)
  const closeModelSelector = () => setSelectorVisible(false)
  const onSelectorSearchChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setSelectorSearch(e.target.value)
    setFilteredModels(prev =>
      prev.filter(m =>
        m.name.toLowerCase().includes(e.target.value.toLowerCase()) ||
        m.id.toLowerCase().includes(e.target.value.toLowerCase())
      )
    )
  }

  const onModelSelect = (model: ModelInfo) => {
    setSelectedModel(model)
    closeModelSelector()
  }

  // Initialize model selector models from catalog
  useEffect(() => {
    if (allModels.length === 0 && Object.keys(modelCatalog).length > 0) {
      const models: ModelInfo[] = []
      for (const [modelId, info] of Object.entries(modelCatalog)) {
        models.push({
          id: modelId,
          name: modelId,
          provider: info.provider_type || 'custom',
          capabilities: info.capabilities || ['language'],
          description: info.context ? `Context: ${info.context}` : undefined,
        })
      }
      models.sort((a, b) => a.name.localeCompare(b.name))
      setAllModels(models)
      setFilteredModels(models)
    }
  }, [modelCatalog, allModels.length])

  // ============ Render Tab Content ============

  // Card component for provider
  const ProviderCard = ({
    provider,
    onToggle,
    onRemove,
    onViewModels,
  }: {
    provider: ProviderConfig
    onToggle: () => void
    onRemove: () => void
    onViewModels: () => void
  }) => {
    const type = provider.type
    const status = provider.status || 'not_configured'

    const statusColor = {
      connected: 'green',
      'not_configured': 'gray',
      connecting: 'yellow',
      error: 'red',
    }[status] || 'gray'

    const statusLabel = {
      connected: 'Connected',
      'not_configured': 'Not Configured',
      connecting: 'Connecting',
      error: 'Error',
    }[status] || 'Unknown'

    const iconMap: Record<ProviderType, typeof Folder | typeof File | typeof Server | typeof Package> = {
      managed: Folder,
      custom: File,
      local: Settings,
      plugin: Package,
      freellmapi: Server,
    }

    return (
      <div
        key={provider.name}
        className="card p-4 bg-gray-850 rounded-lg shadow-sm border-2 border-gray-600 hover:border-gray-500 transition-colors"
        style={{ borderLeftColor: statusColor }}
      >
        <div className="flex items-center justify-between mb-2">
          <div className="flex items-center gap-3">
            <iconMap[type] className="h-5 w-5 text-yellow-400" />
            <span className="font-medium text-gray-100">{provider.name}</span>
          </div>

          <div className="flex items-center gap-2">
            <span
              className={`text-sm ${status === 'connected' ? 'text-green-400' : status === 'error' ? 'text-red-400' : 'text-yellow-400'}`}
            >
              {statusLabel}
            </span>
            <ChevronDown className="h-4 w-4 text-gray-400" />
          </div>
        </div>

        <p className="text-xs text-gray-400 mb-2">
          Type: {type}
        </p>

        {type === 'local' && provider.runner && (
          <div className="mb-3">
            <h3 className="text-sm font-medium mb-1">Runner: {provider.runner}</h3>
            <div className="flex gap-2">
              {localRunnerStates[provider.name] && localRunnerStates[provider.name].is_running ? (
                <button
                  onClick={() => stopLocalRunner(provider.name)}
                  className="px-2 py-1 text-xs text-red-300 bg-red-800 rounded hover:bg-red-700"
                >
                  Stop
                </button>
              ) : (
                <button
                  onClick={() => startLocalRunner(provider.name, provider.runner!)}
                  className="px-2 py-1 text-xs text-green-300 bg-green-800 rounded hover:bg-green-700"
                >
                  Start
                </button>
              )}
            </div>
            {localRunnerStates[provider.name] && localRunnerStates[provider.name].is_running && (
              <p className="text-xxs text-gray-400 mt-1">Status: Connected</p>
            )}
          </div>
        )}

        {type === 'freellmapi' && provider.baseUrl && (
          <div className="mb-3">
            <h3 className="text-sm font-medium mb-1">Proxy Status</h3>
            <p className="text-xxs text-gray-400 mt-1">
              {provider.is_healthy ? 'Healthy' : 'Unhealthy'} -
              {provider.models.length} models configured
            </p>
            <button
              onClick={() => syncFreellmapiCatalog(provider.name)}
              className="mt-1 px-2 py-1 text-xs text-yellow-300 bg-yellow-800 rounded hover:bg-yellow-700"
              disabled={!provider.is_healthy}
            >
              Sync Catalog
            </button>
          </div>
        )}

        {type === 'custom' && provider.baseUrl && (
          <div className="mb-3">
            <h3 className="text-sm font-medium mb-1">Configured Models</h3>
            {provider.models.length > 0 ? (
              <div className="grid grid-cols-2 gap-2 text-xxs">
                {provider.models.map((m: string) => (
                  <span key={m} className="text-gray-300 capitalize hover:text-white transition-colors">
                    {m}
                  </span>
                ))}
              </div>
            ) : (
              <p className="text-xs text-gray-500">No models loaded</p>
            )}
          </div>
        )}

        {type === 'plugin' && (
          <div className="mb-3">
            <h3 className="text-sm font-medium mb-1">Plugin Providers</h3>
            <div className="grid grid-cols-2 gap-2 text-xxs">
              {PLUGIN_PROVIDERS.map(p => (
                <span key={p.id} className="text-gray-300 capitalize hover:text-white transition-colors">
                  {p.name}
                </span>
              ))}
            </div>
          </div>
        )}

        <button
          onClick={onViewModels}
          className="mt-2 w-full text-sm text-blue-400 hover:text-blue-300 underline cursor-pointer"
        >
          View/Edit Models
        </button>

        <button
          onClick={onRemove}
          className="mt-2 w-full text-sm text-red-400 hover:text-red-300 hover:underline cursor-pointer"
        >
          <X className="inline mr-1 h-4 w-4" /> Remove
        </button>
      </div>
    )
  }

  // ============ Tab Panels ============

  const ManagedProvidersTab = () => {
    return (
      <div className="p-4">
        <h2 className="text-xl font-medium mb-4">
          <Folder className="inline mr-2 h-4 w-4" /> Managed Providers
        </h2>

        {managedProviders.length === 0 ? (
          <div className="p-4 text-center text-gray-500">
            No managed providers configured. Add one above to get started.
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {managedProviders.map((provider) => (
              <ProviderCard
                key={provider.name}
                provider={provider}
                onToggle={() => {}}
                onRemove={() => {}}
                onViewModels={() => {}}
              >
                {({ ... }) => {}}
              </ProviderCard>
            ))}
          </div>
        )}

        <div className="mt-4">
          <h3 className="text-sm font-medium mb-2">Add Managed Provider</h3>
          <div className="grid grid-cols-2 gap-3 mb-3">
            <div>
              <select
                onChange={(e) => addManagedProvider(e.target.value)}
                className="w-full bg-gray-800 text-gray-100 border border-gray-600 rounded px-3 py-2"
              >
                <option value="">Select provider</option>
                {Object.keys(MANAGED_PROVIDERS).map((id) => (
                  <option key={id} value={id}>
                    {MANAGED_PROVIDERS[id].name}
                  </option>
                ))}
              </select>
            </div>
            <input
              placeholder="Custom name (optional)"
              className="w-full bg-gray-800 text-gray-100 border border-gray-600 rounded px-3 py-2"
            />
          </div>
          <button
            onClick={() => setRefreshKey(prev => prev + 1)}
            className="w-full bg-blue-600 text-white py-2 rounded hover:bg-blue-500 text-sm"
          >
            <Zap className="inline mr-1 h-4 w-4" /> Add Selected
          </button>
        </div>
      </div>
    )
  }

  const CustomProvidersTab = () => {
    return (
      <div className="p-4">
        <h2 className="text-xl font-medium mb-4">
          <File className="inline mr-2 h-4 w-4" /> Custom Providers
        </h2>

        {customProviders.length === 0 ? (
          <div className="p-4 text-center text-gray-500">
            No custom providers configured. Add one above to get started.
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {customProviders.map((provider) => (
              <ProviderCard
                key={provider.name}
                provider={provider}
                onToggle={() => {}}
                onRemove={() => {}}
                onViewModels={() => {}}
              >
                {({ ... }) => {}}
              </ProviderCard>
            ))}
          </div>
        )}

        <div className="mt-4">
          <h3 className="text-sm font-medium mb-2">Add Custom Provider</h3>
          <div className="grid grid-cols-2 gap-3 mb-3">
            <input
              placeholder="Provider name"
              onChange={(e) => setNewCustomName(e.target.value)}
              value={newCustomName}
              className="w-full bg-gray-800 text-gray-100 border border-gray-600 rounded px-3 py-2"
            />
            <input
              placeholder="API endpoint URL (e.g., https://api.example.com/v1)"
              onChange={(e) => setNewCustomBaseUrl(e.target.value)}
              value={newCustomBaseUrl}
              className="w-full bg-gray-800 text-gray-100 border border-gray-600 rounded px-3 py-2"
            />
          </div>
          <button
            onClick={() => addCustomProvider(newCustomName, newCustomBaseUrl)}
            className="w-full bg-blue-600 text-white py-2 rounded hover:bg-blue-500 text-sm"
          >
            <Plus2 className="inline mr-1 h-4 w-4" /> Add Provider
          </button>
        </div>
      </div>
    )
  }

  const LocalModelsTab = () => {
    return (
      <div className="p-4">
        <h2 className="text-xl font-medium mb-4">
          <Settings className="inline mr-2 h-4 w-4" /> Local Models
        </h2>

        {/* Discovered Local Runners Section */}
        <div className="mb-4">
          <h3 className="text-sm font-medium mb-2">Discovered Local Runners</h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {Object.entries(LOCAL_RUNNER_CONFIGS).map(([runnerId, config]) => (
              <div
                key={runnerId}
                className="p-3 bg-gray-800 rounded-lg border border-gray-600 hover:border-blue-500 transition-colors"
              >
                <div className="flex items-center justify-between mb-1">
                  <span className="font-medium text-gray-100">{config.name}</span>
                  <span className="text-xs text-gray-400">{runnerId}</span>
                </div>
                <p className="text-xxs text-gray-400 mb-1">
                  Base URL: {config.default_base_url}
                </p>
                <p className="text-xxs text-gray-400">
                  Capabilities: {config.capabilities.join(', ')}
                </p>
                {localRunnerStates[runnerId] && (
                  <p className="text-xxs">
                    {localRunnerStates[runnerId].is_running ? 'Running' : 'Stopped'}
                  </p>
                )}
                {!localRunnerStates[runnerId] && (
                  <button
                    onClick={() => startLocalRunner(runnerId, runnerId)}
                    className="mt-1 px-2 py-1 text-xs text-green-300 bg-green-800 rounded hover:bg-green-700"
                  >
                    Start
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>

        {/* Configured Local Providers Section */}
        <div>
          <h3 className="text-sm font-medium mb-2">Configured Local Providers</h3>
          {localProviders.length === 0 ? (
            <div className="p-4 text-center text-gray-500">
              No local providers configured. Add one above to get started.
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {localProviders.map((provider) => (
                <ProviderCard
                  key={provider.name}
                  provider={provider}
                  onToggle={() => {}}
                  onRemove={() => {}}
                  onViewModels={() => {}}
                >
                  {({ ... }) => {}}
                </ProviderCard>
              ))}
            </div>
          )}

          <div className="mt-4">
            <h3 className="text-sm font-medium mb-2">Add Local Provider</h3>
            <div className="grid grid-cols-2 gap-3 mb-3">
              <select
                onChange={(e) => setNewLocalRunner(e.target.value)}
                className="w-full bg-gray-800 text-gray-100 border border-gray-600 rounded px-3 py-2"
              >
                <option value="">Select runner</option>
                {Object.keys(LOCAL_RUNNER_CONFIGS).map((runner) => (
                  <option key={runner} value={runner}>
                    {LOCAL_RUNNER_CONFIGS[runner].name}
                  </option>
                ))}
              </select>
              <input
                placeholder="Provider name"
                onChange={(e) => setNewLocalName(e.target.value)}
                value={newLocalName}
                className="w-full bg-gray-800 text-gray-100 border border-gray-600 rounded px-3 py-2"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <input
                placeholder="Base URL"
                onChange={(e) => setNewLocalBaseUrl(e.target.value)}
                value={newLocalBaseUrl}
                className="w-full bg-gray-800 text-gray-100 border border-gray-600 rounded px-3 py-2"
              />
            </div>
            <button
              onClick={() => addLocalProvider(newLocalName, newLocalRunner, newLocalBaseUrl)}
              className="w-full bg-blue-600 text-white py-2 rounded hover:bg-blue-500 text-sm"
            >
              <Plus2 className="inline mr-1 h-4 w-4" /> Add Provider
            </button>
          </div>
        </div>
      </div>
    )
  }

  const PluginsTab = () => {
    return (
      <div className="p-4">
        <h2 className="text-xl font-medium mb-4">
          <Package className="inline mr-2 h-4 w-4" /> Plugins
        </h2>

        <p className="text-sm text-gray-400 mb-4">
          Plugin-based providers can be installed via the plugin system.
        </p>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          {PLUGIN_PROVIDERS.map((p) => (
            <div
              key={p.id}
              className="p-4 bg-gray-800 rounded-lg border border-gray-600 hover:border-blue-500 transition-colors"
            >
              <h3 className="text-sm font-medium mb-2">{p.name}</h3>
              <p className="text-xxs text-gray-400">{p.description}</p>
              <p className="text-xs text-gray-500">Not currently installed</p>
            </div>
          ))}
        </div>

        <div className="mt-4">
          <h3 className="text-sm font-medium mb-2">Install Plugin Provider</h3>
          <p className="text-xs text-gray-500">Plugin installation is handled through the Comet plugin system.</p>
          <button
            className="w-full bg-green-600 text-white py-2 rounded hover:bg-green-500 text-sm mt-2"
          >
            <Package className="inline mr-1 h-4 w-4" /> Manage Plugins
          </button>
        </div>
      </div>
    )
  }

  const FreeLlmapiTab = () => {
    return (
      <div className="p-4">
        <h2 className="text-xl font-medium mb-4">
          <Server className="inline mr-2 h-4 w-4" /> Free LLM API
        </h2>

        {/* Free LLM API Status */}
        {freellmapiProviders.length > 0 ? (
          <div className="mb-4 p-3 bg-gray-800 rounded-lg border border-gray-600">
            <h3 className="text-sm font-medium mb-2">Proxy Status</h3>
            <div className="grid grid-cols-2 gap-4">
              {freellmapiProviders.map((provider) => (
                <div key={provider.name} className="p-2">
                  <p className="text-xs font-medium text-gray-100">{provider.name}</p>
                  <p
                    className={`text-xxs ${provider.is_healthy ? 'text-green-400' : 'text-red-400'}`}
                  >
                    {provider.is_healthy ? 'Healthy' : 'Unhealthy'}
                  </p>
                  <p className="text-xxs text-gray-400">Models: {provider.models.length}</p>
                  <button
                    onClick={() => syncFreellmapiCatalog(provider.name)}
                    className="mt-1 px-2 py-1 text-xs text-yellow-300 bg-yellow-800 rounded hover:bg-yellow-700"
                  >
                    Sync Catalog
                  </button>
                </div>
              ))}
            </div>
          </div>
        ) : (
          <div className="p-4 text-center text-gray-500">
            No Free LLM API providers configured. Add one above to get started.
          </div>
        )}

        {/* Enabled Providers Configuration */}
        <div className="mt-4">
          <h3 className="text-sm font-medium mb-2">Enabled Providers</h3>
          <p className="text-xs text-gray-400 mb-3">
          Select which providers are available through the freellmapi proxy:
          </p>
          <div className="grid grid-cols-2 gap-2">
            {['openai', 'anthropic', 'google', 'groq', 'deepseek', 'xai', 'perplexity', 'together'].map(
              (provider) => (
                <label
                  key={provider}
                  className="flex items-center gap-2 px-3 py-1 bg-gray-700 rounded hover:bg-gray-600 transition-colors"
                >
                  <input
                    type="checkbox"
                    defaultChecked
                    className="w-4 h-4 text-blue-600"
                  />
                  {provider}
                </label>
              )
            )}
          </div>
          <button
            onClick={() => setFreellmapiProviders(prev =>
              prev.map(p => p.name === 'default' ? { ...p, enabled_providers: ['openai', 'anthropic', 'google'] } : p)
            )}
            className="mt-2 w-full bg-blue-600 text-white py-2 rounded hover:bg-blue-500 text-sm"
          >
            <Zap className="inline mr-1 h-4 w-4" /> Set as Default Enabled
          </button>
        </div>

        {/* Model Catalog Sync Status */}
        <div className="mt-4">
          <h3 className="text-sm font-medium mb-2">Model Catalog Sync</h3>
          <p className="text-xs text-gray-400 mb-2">
            Sync models from freellmapi server to build the unified model catalog.
          </p>
          <button
            onClick={() => setRefreshKey(prev => prev + 1)}
            className="w-full bg-gray-700 text-gray-200 py-2 rounded hover:bg-gray-600 text-sm mt-1"
          >
            <Loader2 className="inline mr-1 h-4 w-5 animate-spin" /> Check Sync Status
          </button>
        </div>
      </div>
    )
  }

  // ============ Model Selector Component ============

  const ModelSelector = () => {
    const { filteredModels, setFilteredModels, searchQuery, setSearchQuery } = useSelectorHook()

    return (
      <div className="fixed inset-0 bg-black/50 backdrop-blur-sm z-50 hidden" id="selector-overlay">
        <div className="relative top-20 left-1/2 -translate-x-1/2 bg-gray-900 rounded-lg p-6 max-w-md w-full shadow-xl">
          <div className="flex mb-4">
            <X className="h-6 w-6 text-gray-400 hover:text-white" onClick={closeModelSelector} />
            <h2 className="ml-4 text-xl font-medium">Select Model</h2>
          </div>

          <div className="mb-4">
            <div className="flex">
              <Search className="h-5 w-5 text-gray-400" />
              <input
                type="text"
                placeholder="Search models..."
                value={searchQuery}
                onChange={onSelectorSearchChange}
                className="flex-1 bg-gray-800 text-gray-100 border border-gray-600 rounded px-3 py-2 pl-8 focus:outline-none focus:border-blue-500"
              />
            </div>
          </div>

          <div className="h-64 overflow-y-auto space-y-1">
            {filteredModels.map((model) => (
              <div
                key={model.id}
                onClick={() => onModelSelect(model)}
                className="p-3 bg-gray-850 rounded-lg border border-gray-600 hover:border-blue-500 cursor-pointer transition-colors"
              >
                <div className="flex items-center justify-between">
                  <span className="font-medium text-sm capitalize">
                    {model.name || model.id}
                  </span>
                  <span className="text-xs text-gray-400 capitalize">
                    {model.provider}
                  </span>
                </div>
                <p className="text-xxs text-gray-400 line-clamp-1">
                  {model.description || 'No description available'}
                </p>
              </div>
            ))}
          </div>

          {filteredModels.length === 0 && (
            <p className="mt-4 text-center text-gray-500">
              No models found. Try adjusting your search.
            </p>
          )}
        </div>
      </div>
    )
  }

  // ============ Unified Model Selector Hook ============

  // Hook to access selector state from outside
  const selectorRef = useRef({
    open: openModelSelector,
    close: closeModelSelector,
    onSearchChange: onSelectorSearchChange,
    onModelSelect,
    filteredModels,
    selectorVisible,
  })

  // Initialize selector models
  useEffect(() => {
    if (allModels.length > 0) {
      setFilteredModels(allModels)
    }
  }, [allModels])

  // ============ Render Main Component ============

  return (
    <div className="min-h-screen bg-gray-950 text-gray-100">
      <header className="border-b border-gray-700 bg-gray-900/80 backdrop-blur-sm sticky top-0 z-10">
        <div className="max-w-7xl mx-auto px-6 py-4">
          <div className="flex items-center justify-between">
            <h1 className="text-2xl font-bold">
              <Settings className="inline mr-2 h-5 w-5" />
              Models Settings
            </h1>

            <div className="flex items-center gap-2">
              <button
                onClick=openModelSelector
                className="px-4 py-2 bg-blue-600 text-white rounded hover:bg-blue-500 text-sm transition-colors"
                aria-label="Select model"
              >
                <Zap className="inline mr-1 h-4 w-4" /> Model Selector
              </button>
              <RefreshCw
                onClick={() => setRefreshKey(prev => prev + 1)}
                className="h-5 w-5 text-gray-400 hover:text-blue-500 transition-colors"
              />
            </div>
          </div>
        </div>
      </header>

      {/* Model Selector Overlay */}
      <ModelSelector />

      <main className="max-w-7xl mx-auto p-6">
        {/* Tabs */}
        <div className="flex border-b border-gray-700 mb-6">
          {TABS.map((tabInfo) => (
            <button
              key={tabInfo.name}
              onClick={() => setTab(tabInfo.name)}
              className={`
                px-4 py-2 text-sm font-medium ${tab === tabInfo.name
                  ? 'bg-blue-600 text-white'
                  : 'text-gray-300 hover:text-gray-200 transition-colors'}
                border-b-2 ${tab === tabInfo.name ? 'border-blue-600' : 'border-transparent'}
              `}
              >
                {tabInfo.icon === Folder && <Folder className="inline mr-1 h-4 w-4" />}
                {tabInfo.icon === File && <File className="inline mr-1 h-4 w-4" />}
                {tabInfo.icon === Settings && <Settings className="inline mr-1 h-4 w-4" />}
                {tabInfo.icon === BarChart2 && <BarChart2 className="inline mr-1 h-4 w-4" />}
                {tabInfo.icon === Server && <Server className="inline mr-1 h-4 w-4" />}
                {tabInfo.name}
              </button>
            )
          )}
        </div>

        {/* Tab Content */}
        {tab === 'managed' && <ManagedProvidersTab />}
        {tab === 'custom' && <CustomProvidersTab />}
        {tab === 'local' && <LocalModelsTab />}
        {tab === 'plugin' && <PluginsTab />}
        {tab === 'freellmapi' && <FreeLlmapiTab />}
      </main>
    </div>
  )
}

// Helper hook for model selector
function useSelectorHook() {
  const [searchQuery, setSearchQuery] = useState('')
  const [allModels, setAllModels] = useState<ModelInfo[]>([])
  const [filteredModels, setFilteredModels] = useState<ModelInfo[]>([])

  return {
    searchQuery,
    setSearchQuery,
    allModels,
    setAllModels,
    filteredModels,
    setFilteredModels,
  }
}