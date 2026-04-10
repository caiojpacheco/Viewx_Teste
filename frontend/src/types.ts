// ────────────────────────────────────────────────────────────
// Tipos compartilhados do ViewX
// ────────────────────────────────────────────────────────────

export interface ReelItem {
  id: string
  url: string
  thumbnail_url: string | null
  published_at: string | null   // ISO8601
  views: number | null
  likes: number | null
  comments: number | null
  caption: string | null
  facebook_crosspost: boolean
  facebook_url: string | null
}

export interface ReelsResponse {
  username: string
  profile_pic_url: string | null
  full_name: string | null
  followers: number | null
  reels: ReelItem[]
  scraped_at: string
  scraper_method: string
}

export interface ErrorResponse {
  error: 'user_not_found' | 'private_account' | 'rate_limited' | 'scraping_failed'
  message: string
  username: string | null
}

export type AppState =
  | { status: 'idle' }
  | { status: 'loading'; username: string }
  | { status: 'success'; data: ReelsResponse }
  | { status: 'error'; error: ErrorResponse }
