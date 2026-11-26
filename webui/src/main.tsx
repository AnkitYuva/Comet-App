import React from 'react'
import ReactDOM from 'react-dom/client'
import { ProviderManagementPage } from './components/ProviderManagement'
import { Chat } from './components/Chat'

ReactDOM.createRoot(document.getElementById('root') as HTMLElement).render(
  <React.StrictMode>
    <div className="min-h-screen flex w-full">
      {/* Left sidebar: Provider Management */}
      <div className="w-64 border-right border-gray-700 flex-shrink-0">
        <ProviderManagementPage />
      </div>

      {/* Right chat area */}
      <div className="flex-1 flex flex-col">
        <Chat />
      </div>
    </div>
  </React.StrictMode>
)