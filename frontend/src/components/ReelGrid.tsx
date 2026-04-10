'use client'

import { ReelsResponse } from '@/types'
import { formatFollowers } from '@/utils'
import ReelCard from './ReelCard'
import Image from 'next/image'

interface ReelGridProps {
  data: ReelsResponse
}

const METHOD_LABELS: Record<string, string> = {
  api_curl_cffi: 'API Direta',
  playwright_network_intercept: 'Playwright (rede)',
  playwright_dom_json: 'Playwright (DOM)',
  playwright_html_links: 'Playwright (HTML)',
}

export default function ReelGrid({ data }: ReelGridProps) {
  const methodLabel = METHOD_LABELS[data.scraper_method] || data.scraper_method

  return (
    <section aria-label={`Reels de @${data.username}`}>
      {/* ── Profile Header ── */}
      <div className="profile-header" id="profile-header">
        {data.profile_pic_url ? (
          <Image
            src={data.profile_pic_url}
            alt={`Foto de perfil de @${data.username}`}
            width={64}
            height={64}
            className="profile-pic"
            unoptimized
          />
        ) : (
          <div className="profile-pic-placeholder" aria-hidden="true">
            📸
          </div>
        )}

        <div className="profile-info">
          <h1 className="profile-username">@{data.username}</h1>
          {data.full_name && (
            <p className="profile-name">{data.full_name}</p>
          )}
          <div className="profile-meta">
            {data.followers != null && (
              <span className="profile-followers">
                <span>{formatFollowers(data.followers)}</span>
              </span>
            )}
            <span className="method-badge">
              <span aria-hidden="true">⚡</span>
              {methodLabel}
            </span>
          </div>
        </div>

        <div className="result-info">
          <div className="reels-count">{data.reels.length}</div>
          <div className="reels-label">Reels encontrados</div>
        </div>
      </div>

      {/* ── Grid de Reels ── */}
      <div
        className="reel-grid"
        id="reel-grid"
        role="list"
        aria-label={`${data.reels.length} Reels de @${data.username}`}
      >
        {data.reels.map((reel, index) => (
          <div key={reel.id} role="listitem">
            <ReelCard reel={reel} index={index} />
          </div>
        ))}
      </div>
    </section>
  )
}
