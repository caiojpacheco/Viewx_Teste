// ────────────────────────────────────────────────────────────
// Funções utilitárias de formatação
// ────────────────────────────────────────────────────────────

/**
 * Formata um número em formato compacto: 1200000 → "1.2M"
 */
export function formatNumber(n: number | null | undefined): string {
  if (n == null) return '—'
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1).replace('.0', '')}M`
  if (n >= 1_000) return `${(n / 1_000).toFixed(1).replace('.0', '')}K`
  return n.toLocaleString('pt-BR')
}

/**
 * Retorna data relativa em português: "há 3 dias", "há 2 semanas"
 */
export function formatRelativeDate(isoDate: string | null): string {
  if (!isoDate) return 'data desconhecida'

  const date = new Date(isoDate)
  if (isNaN(date.getTime())) return 'data inválida'

  const now = new Date()
  const diffMs = now.getTime() - date.getTime()
  const diffSec = Math.floor(diffMs / 1000)
  const diffMin = Math.floor(diffSec / 60)
  const diffHour = Math.floor(diffMin / 60)
  const diffDay = Math.floor(diffHour / 24)
  const diffWeek = Math.floor(diffDay / 7)
  const diffMonth = Math.floor(diffDay / 30)
  const diffYear = Math.floor(diffDay / 365)

  if (diffSec < 60) return 'agora mesmo'
  if (diffMin < 60) return `há ${diffMin} minuto${diffMin !== 1 ? 's' : ''}`
  if (diffHour < 24) return `há ${diffHour} hora${diffHour !== 1 ? 's' : ''}`
  if (diffDay < 7) return `há ${diffDay} dia${diffDay !== 1 ? 's' : ''}`
  if (diffWeek < 4) return `há ${diffWeek} semana${diffWeek !== 1 ? 's' : ''}`
  if (diffMonth < 12) return `há ${diffMonth} mês${diffMonth !== 1 ? 'es' : ''}`
  return `há ${diffYear} ano${diffYear !== 1 ? 's' : ''}`
}

/**
 * Formata número de seguidores: 1_234_567 → "1.2M seguidores"
 */
export function formatFollowers(n: number | null): string {
  if (n == null) return ''
  return `${formatNumber(n)} seguidores`
}

/**
 * Mapeia código de erro para emoji e título amigável
 */
export function getErrorMeta(errorCode: string): { emoji: string; title: string } {
  switch (errorCode) {
    case 'user_not_found':
      return { emoji: '🔍', title: 'Usuário não encontrado' }
    case 'private_account':
      return { emoji: '🔒', title: 'Conta privada' }
    case 'rate_limited':
      return { emoji: '⏳', title: 'Limite de requisições' }
    case 'scraping_failed':
    default:
      return { emoji: '⚡', title: 'Erro ao buscar dados' }
  }
}
