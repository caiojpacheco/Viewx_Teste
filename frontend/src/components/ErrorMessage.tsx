'use client'

import { ErrorResponse } from '@/types'
import { getErrorMeta } from '@/utils'

interface ErrorMessageProps {
  error: ErrorResponse
  onRetry: () => void
}

const ERROR_HINTS: Record<string, string> = {
  user_not_found: 'Verifique se o username está correto. Perfis deletados ou banidos também aparecem como não encontrados.',
  private_account: 'Contas privadas não expõem Reels publicamente. Peça ao influenciador para tornar o perfil público.',
  rate_limited: 'O Instagram limitou as requisições do servidor. Aguarde alguns minutos e tente novamente.',
  scraping_failed: 'O Instagram pode estar temporariamente bloqueando o acesso. Tente novamente em alguns minutos ou com outro username.',
}

export default function ErrorMessage({ error, onRetry }: ErrorMessageProps) {
  const { emoji, title } = getErrorMeta(error.error)
  const hint = ERROR_HINTS[error.error] || ''

  return (
    <div className="error-container" role="alert" id="error-container">
      <span className="error-icon" aria-hidden="true">{emoji}</span>

      <div className="error-code-badge">{error.error.replace(/_/g, ' ')}</div>

      <h2 className="error-title">{title}</h2>

      <p className="error-message">
        {error.message}
      </p>

      {hint && (
        <p style={{ fontSize: 13, color: 'var(--text-muted)', marginBottom: 24, lineHeight: 1.6 }}>
          💡 {hint}
        </p>
      )}

      <button
        id="retry-button"
        className="retry-button"
        onClick={onRetry}
        type="button"
      >
        <span>↺</span>
        Tentar novamente
      </button>
    </div>
  )
}
