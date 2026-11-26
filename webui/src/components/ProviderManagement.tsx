import React, { useState, useEffect, useRef } from 'react'
import {
  Folder, File, Settings, Layout,
  BarChart2, Server,
  RefreshCw, AlertCircle, CheckCircle,
  Loader2, X,
  Menu, ChevronDown,
  Package, Zap, Plus2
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
}

interface ModelInfo {
  id: string
  name: string
  provider: ProviderType
  capabilities: string[]
  description?: string
}

export function ProviderManagementPage() {
  const [providers, setProviders] = useState<ProviderConfig[]>([])
  const [models, setModels] = useState<ModelInfo[]>([])
  const [selectedProvider, setSelectedProvider] = useState<ProviderConfig | null>(null)
  const [loading, setLoading] = useState(false)
  const [refreshKey, setRefreshKey] = useState(0)

  // Load providers from backend
  useEffect(() => {
    loadProviders()
    loadModels()
  }, [refreshKey])

  async function loadProviders() {
    setLoading(true)
    try {
      const resp = await fetch('/api/providers')
      const data = await resp.json()
      setProviders(data.providers || [])
    } catch (e) {
      console.error('Failed to load providers:', e)
    } finally {
      setLoading(false)
    }
  }

  async function loadModels() {
    setLoading(true)
    try {
      const resp = await fetch('/api/local-models')
      const data = await resp.json()
      setModels(data.models || [])
    } catch (e) {
      console.error('Failed to load models:', e)
    } finally {
      setLoading(false)
    }
  }

  // Add new provider
  const [newProviderName, setNewProviderName] = useState('')
  const [newProviderType, setNewProviderType] = useState<ProviderType>('managed')

  const addProvider = async () => {
    if (!newProviderName.trim()) return

    const provider: ProviderConfig = {
      type: newProviderType,
      name: newProviderName,
      enabled: true,
      models: [],
    }

    try {
      const resp = await fetch('/api/providers', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(provider),
      })
      const data = await resp.json()
      if (data.success) {
        setProviders(prev => [...prev, provider])
        setNewProviderName('')
        setRefreshKey(prev => prev + 1)
      }
    } catch (e) {
      console.error('Failed to add provider:', e)
    }
  }

  // Remove provider
  const removeProvider = async (name: string) => {
    try {
      await fetch(`/api/providers/${name}`, { method: 'DELETE' })
      setProviders(prev => prev.filter(p => p.name !== name))
      setRefreshKey(prev => prev + 1)
    } catch (e) {
      console.error('Failed to remove provider:', e)
    }
  }

  // Add model to provider
  const addModel = async (providerName: string, modelId: string) => {
    try {
      await fetch(`/api/local-models`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ provider: providerName, modelId }),
      })
      setRefreshKey(prev => prev + 1)
    } catch (e) {
      console.error('Failed to add model:', e)
    }
  }

  // Remove model from provider
  const removeModel = async (modelId: string) => {
    try {
      await fetch(`/api/local-models/${modelId}`, { method: 'DELETE' })
      setRefreshKey(prev => prev + 1)
    } catch (e) {
      console.error('Failed to remove model:', e)
    }
  }

  return (
    <div className="min-h-screen bg-gray-950 text-gray-100 p-6">
      <header className="mb-6">
        <h1 className="text-3xl font-bold mb-2">
          <Settings className="inline mr-2 h-5 w-5" />
          Provider Management
        </h1>
        <p className="text-sm text-gray-400">
          Manage AI model providers and their configurations
        </p>
      </header>

      {/* Add Provider Form */}
      <div className="card mb-4 p-4 bg-gray-900 rounded-lg shadow-sm">
        <h2 className="text-xl font-semibold mb-4">
          <Zap className="inline mr-2 h-4 w-4" />
          Add New Provider
        </h2>

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="block text-sm mb-1">Provider Name</label>
            <input
              value={newProviderName}
              onChange={(e) => setNewProviderName(e.target.value)}
              placeholder="e.g., openai, ollama, custom"
              className="w-full bg-gray-800 text-gray-100 border border-gray-600 rounded px-3 py-2"
            />
          </div>

          <div>
            <label className="block text-sm mb-1">Type</label>
            <select
              value={newProviderType}
              onChange={(e) => setNewProviderType(e.target.value as ProviderType)}
              className="w-full bg-gray-800 text-gray-100 border border-gray-600 rounded px-3 py-2"
            >
              <option value="managed">Managed (API keys)</option>
              <option value="custom">Custom API</option>
              <option value="local">Local Model</option>
              <option value="plugin">Plugin</option>
              <option value="freellmapi">Free LLM API</option>
            </select>
          </div>
        </div>

        <button
          onClick={addProvider}
          className="mt-4 w-full bg-blue-600 text-white py-2 rounded hover:bg-blue-500"
        >
          <Zap className="inline mr-1 h-4 w-4" />
          Add Provider
        </button>
      </div>

      {/* Providers List */}
      <div>
        {loading ? (
          <div className="p-4 text-center">
            <Loader2 className="inline mr-2 h-5 w-5 animate-spin" />
            Loading providers...
          </div>
        ) : providers.length === 0 ? (
          <div className="p-4 text-center text-gray-500">
            No providers configured. Add one above to get started.
          </div>
        ) : (
          <div className="space-y-3">
            {providers.map((provider) => (
              <div
                key={provider.name}
                className="card p-4 bg-gray-850 rounded-lg"
                style={{ borderLeft: `4px ${provider.enabled ? 'green' : 'red'} solid` }}
              >
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-3">
                    {(() => {
                      switch (provider.type) {
                        case 'freellmapi': return <Server className="h-5 w-5 text-yellow-400" />
                        case 'local': return <File className="h-5 w-5 text-yellow-400" />
                        case 'managed': return <Folder className="h-5 w-5 text-yellow-400" />
                        case 'custom': return <X className="h-5 w-5 text-yellow-400" />
                        case 'plugin': return <Package className="h-5 w-5 text-yellow-400" />
                        default: return <Package className="h-5 w-5 text-yellow-400" />
                      }
                    })()}
                    <span className="font-medium">{provider.name}</span>
                  </div>

                  <div className="flex items-center gap-2">
                    <span className={provider.enabled ? 'text-sm text-green-400' : 'text-sm text-red-400'}>
                      {provider.enabled ? 'Enabled' : 'Disabled'}
                    </span>
                    <ChevronDown className="h-4 w-4 text-gray-500" />
                  </div>
                </div>

                <p className="text-xs text-gray-400 mt-1">
                  Type: {provider.type}
                </p>

                <div className="mt-3">
                  <h3 className="text-sm font-medium mb-2">
                    Models ({provider.models.length})
                  </h3>

                  {provider.models.length === 0 ? (
                    <p className="text-xs text-gray-500">No models loaded</p>
                  ) : (
                    <div className="grid grid-cols-2 gap-2">
                      {provider.models.map((model) => (
                        <span
                          key={model}
                          className="text-xxs text-gray-300 capitalize hover:text-white transition-colors"
                        >
                          {model}
                        </span>
                      ))}
                    </div>
                  )}
                </div>

                <button
                  onClick={() => setSelectedProvider(provider)}
                  className="mt-2 w-full text-sm text-blue-400 hover:text-blue-300 underline"
                >
                  View/Edit Models
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Selected Provider Details */}
      {selectedProvider && (
        <div className="mt-6 p-4 bg-gray-850 rounded-lg">
          <h2 className="text-xl font-medium mb-4">
            <Settings className="inline mr-2 h-4 w-4" />
            {selectedProvider.name} Details
          </h2>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-sm mb-1">Type</label>
              <p className="text-sm font-medium">{selectedProvider.type}</p>
            </div>
            <div>
              <label className="block text-sm mb-1">Enabled</label>
              <select
                onChange={(e) => {
                  // Toggle enabled state
                  const updated = { ...selectedProvider, enabled: e.target.value === 'true' }
                  // Would call API to update
                  setSelectedProvider(updated)
                }}
                className="w-full bg-gray-800 text-gray-100 border rounded px-2 py-1"
              >
                <option value="true">Yes</option>
                <option value="false">No</option>
              </select>
            </div>
          </div>

          <button
            onClick={() => setSelectedProvider(null)}
            className="mt-3 w-full text-sm text-red-400 hover:text-red-300"
          >
            <X className="inline mr-1 h-4 w-4" />
            Close
          </button>
        </div>
      )}

      {/* Models Browser */}
      <div className="mt-6">
        <h2 className="text-xl font-medium mb-4">
          <Folder className="inline mr-2 h-4 w-4" />
          Model Browser
        </h2>

        <div className="grid grid-cols-3 gap-3">
          {models.map((model) => (
            <div
              key={model.id}
              className="p-3 bg-gray-850 rounded-lg border border-gray-600 hover:border-blue-500 transition-colors"
            >
              <div className="flex items-center justify-between">
                <span className="font-medium text-sm capitalize">
                  {model.name || model.id}
                </span>
                <span className="text-xs text-gray-400 capitalize">
                  {model.provider}
                </span>
              </div>
              <p className="text-xs text-gray-400 line-clamp-2 mt-1">
                {model.description || 'No description available'}
              </p>
            </div>
          ))}
        </div>

        {models.length === 0 && (
          <p className="mt-4 text-center text-gray-500">
            No models found. Providers may need to be configured first.
          </p>
        )}
      </div>
    </div>
  )
}