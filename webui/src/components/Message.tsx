import React from 'react'
import { User, Assistant, File, Image, Mic, Speaker, Loader2, X, Clock, ChevronDown } from 'lucide-react'

// Message content types
type MessageContentText = { type: 'text'; text: string }
type MessageContentImage = { type: 'image'; src: string; caption?: string }
type MessageContentFile = { type: 'file'; name: string; size: string; downloadUrl?: string }
type MessageContentAudio = { type: 'audio'; src: string }

// Union type for all content
type MessageContent =
  | MessageContentText
  | MessageContentImage
  | MessageContentFile
  | MessageContentAudio

// Message role
type MessageRole = 'user' | 'assistant' | 'system'

// Message interface
interface MessageProps {
  message: {
    id: string
    role: MessageRole
    content: MessageContent[]
    timestamp: number
    loading?: boolean
  }
  onFileClick?: (downloadUrl: string) => void
}

export function Message({ message, onFileClick }: MessageProps) {
  const { id, role, content, timestamp } = message
  const isUser = role === 'user'
  const isAssistant = role === 'assistant'
  const isSystem = role === 'system'

  // Extract text content
  const textContent = content
    .filter((c): c is MessageContentText => c.type === 'text')
    .map((c) => c.text)
    .join(' ')

  // Extract image content
  const imageContent = content.filter((c): c is MessageContentImage => c.type === 'image')

  // Extract file content
  const fileContent = content.filter((c): c is MessageContentFile => c.type === 'file')

  // Extract audio content
  const audioContent = content.filter((c): c is MessageContentAudio => c.type === 'audio')

  // Get avatar based on role
  const getAvatar = () => {
    if (isUser) return <User className="h-4 w-4" />
    if (isAssistant) return <Assistant className="h-4 w-4" />
    return <Clock className="h-4 w-4 text-gray-400" />
  }

  // Get bubble class name
  const getBubbleClass = () => {
    if (isUser) return 'bg-blue-600 text-white'
    if (isAssistant) return 'bg-gray-800 text-gray-100'
    return 'bg-gray-700 text-gray-300'
  }

  // Get text color class
  const getTextColorClass = () => {
    if (isUser) return 'text-white'
    if (isAssistant) return 'text-gray-100'
    return 'text-gray-300'
  }

  // Format timestamp
  const formatTimestamp = () => new Date(timestamp).toLocaleTimeString()

  return (
    <div className="mb-4" id={`message-${id}`}>
      {/* Avatar and message container */}
      <div className="flex items-start gap-3">

        {/* Avatar */}
        <div className="mt-1 flex-shrink-0">
          {getAvatar()}
        </div>

        {/* Message bubble */}
        <div className={`p-4 rounded-lg max-w-[80%] ${getBubbleClass()}`}>
          {/* System message styling */}
          {isSystem && (
            <p className="text-xs text-gray-400 mb-2 capitalize">
              {textContent || 'System message'}
            </p>
          )}

          {/* Text content */}
          {isUser ? (
            <p className="break-keep whitespace-pre-wrap text-white">{textContent}</p>
          ) : (
            <>
              {/* Text content */}
              <p className="break-keep whitespace-pre-wrap text-gray-100">
                {textContent}
              </p>

              {/* Image attachments */}
              {imageContent.length > 0 && (
                <div className="mt-3">
                  {imageContent.map((img, i) => (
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
              {fileContent.length > 0 && (
                <div className="mt-3 flex flex-wrap gap-2">
                  {fileContent.map((f, i) => (
                    <div
                      key={i}
                      className="flex items-center gap-2 text-xs text-gray-500"
                    >
                      {f.downloadUrl ? (
                        <>
                          <a
                            href={f.downloadUrl}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="underline text-blue-400 hover:text-blue-300"
                          >
                            {f.name}
                          </a>
                          <span className={f.size ? `ml-1 text-[0.7em] text-gray-400` : ''}>
                            {f.size}
                          </span>
                        </>
                      ) : (
                        <span>{f.name}</span>
                      )}
                    </div>
                  ))}
                </div>
              )}

              {/* Audio attachments */}
              {audioContent.length > 0 && (
                <div className="mt-3">
                  {audioContent.map((aud, i) => (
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
        <div className="mt-1 text-xs text-gray-500 flex-shrink-0">
          {formatTimestamp()}
        </div>
      </div>
    </div>
  )
}