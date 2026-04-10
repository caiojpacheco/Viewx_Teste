'use client'

import Image from 'next/image'
import { ReelItem } from '@/types'
import { formatNumber, formatRelativeDate } from '@/utils'

interface ReelCardProps {
  reel: ReelItem
  index: number
}

function thumbnailSrc(url: string | null | undefined): string | null {
  if (!url) return null
  return `/api/proxy/image?url=${encodeURIComponent(url)}`
}

export default function ReelCard({ reel, index }: ReelCardProps) {
  return (
    <article
      className="reel-card"
      style={{ animationDelay: `${index * 40}ms`, opacity: 0, animation: `fadeInUp 0.4s ease ${index * 40}ms forwards` }}
    >
      <a
        href={reel.url}
        target="_blank"
        rel="noopener noreferrer"
        className="reel-card-link"
        id={`reel-card-${reel.id}`}
        aria-label={`Abrir Reel ${index + 1} no Instagram`}
      >
        {/* ── Thumbnail ── */}
        <div className="reel-thumbnail">
          {thumbnailSrc(reel.thumbnail_url) ? (
            <Image
              src={thumbnailSrc(reel.thumbnail_url)!}
              alt={`Thumbnail do Reel ${index + 1}`}
              fill
              sizes="(max-width: 640px) 50vw, (max-width: 1024px) 33vw, 25vw"
              style={{ objectFit: 'cover' }}
              unoptimized
            />
          ) : (
            <div className="thumbnail-placeholder">
              <span className="thumbnail-placeholder-icon">🎬</span>
              <span className="thumbnail-placeholder-text">Sem thumbnail</span>
            </div>
          )}

          <div className="thumbnail-overlay" aria-hidden="true" />

          {/* Número do reel */}
          <span className="reel-index-badge" aria-label={`Reel número ${index + 1}`}>
            #{index + 1}
          </span>

          {/* Views badge */}
          {reel.views != null && (
            <div className="reel-views-badge" aria-label={`${formatNumber(reel.views)} visualizações`}>
              <span aria-hidden="true">▶</span>
              <span>{formatNumber(reel.views)}</span>
            </div>
          )}

          {/* Cross-post Facebook badge */}
          {reel.facebook_crosspost && (
            <div className="fb-badge" title={reel.facebook_url || 'Detectado como cross-post Facebook'}>
              FB
            </div>
          )}
        </div>

        {/* ── Card Body ── */}
        <div className="reel-card-body">
          {/* Métricas */}
          <div className="reel-metrics">
            <div className="metric-item">
              <span className="metric-value likes" aria-label={`${formatNumber(reel.likes)} likes`}>
                ♥ {formatNumber(reel.likes)}
              </span>
              <span className="metric-label">Likes</span>
            </div>
            <div className="metric-item">
              <span className="metric-value comments" aria-label={`${formatNumber(reel.comments)} comentários`}>
                💬 {formatNumber(reel.comments)}
              </span>
              <span className="metric-label">Comentários</span>
            </div>
          </div>

          {/* Caption (BÔNUS) */}
          {reel.caption && (
            <p className="reel-caption" title={reel.caption}>
              {reel.caption}
            </p>
          )}

          {/* Footer: data + link */}
          <div className="reel-footer">
            <span className="reel-date" aria-label={`Publicado ${formatRelativeDate(reel.published_at)}`}>
              <span aria-hidden="true">🕐</span>
              {formatRelativeDate(reel.published_at)}
            </span>
            <span className="reel-link-btn">
              Ver Reel ↗
            </span>
          </div>
        </div>
      </a>
    </article>
  )
}
