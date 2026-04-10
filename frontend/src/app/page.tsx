'use client'

import { useState } from 'react'
import SearchBar from '@/components/SearchBar'
import LoadingState from '@/components/LoadingState'
import ErrorMessage from '@/components/ErrorMessage'
import ReelGrid from '@/components/ReelGrid'
import { AppState, ReelsResponse, ErrorResponse } from '@/types'

// URL da API — usa proxy do Next.js em produção, direto em dev
const API_BASE =
  process.env.NEXT_PUBLIC_API_URL
    ? `${process.env.NEXT_PUBLIC_API_URL}/api`
    : '/api'

export default function HomePage() {
  const [state, setState] = useState<AppState>({ status: 'idle' })
  const [currentUsername, setCurrentUsername] = useState('')

  async function handleSearch(username: string) {
    setCurrentUsername(username)
    setState({ status: 'loading', username })

    try {
      const res = await fetch(`${API_BASE}/reels?username=${encodeURIComponent(username)}`, {
        signal: AbortSignal.timeout(120_000), // 2 minutos de timeout no fetch
      })

      if (res.ok) {
        const data: ReelsResponse = await res.json()
        setState({ status: 'success', data })
      } else {
        const error: ErrorResponse = await res.json()
        setState({ status: 'error', error })
      }
    } catch (err: unknown) {
      const isTimeout =
        err instanceof DOMException && err.name === 'TimeoutError'

      setState({
        status: 'error',
        error: {
          error: 'scraping_failed',
          message: isTimeout
            ? 'A requisição excedeu o tempo limite. O Instagram pode estar lento ou bloqueando o acesso.'
            : 'Não foi possível conectar ao servidor. Verifique se o backend está rodando.',
          username,
        },
      })
    }
  }

  function handleRetry() {
    setState({ status: 'idle' })
    setCurrentUsername('')
  }

  return (
    <>
      {/* ── Header ── */}
      <header className="header" role="banner">
        <div className="container">
          <div className="header-inner">
            <div className="logo">
              <div className="logo-icon" aria-hidden="true">📊</div>
              <span className="logo-text">ViewX</span>
            </div>
            <div className="badge">
              <span aria-hidden="true">✦</span>
              Análise de Influenciadores
            </div>
          </div>
        </div>
      </header>

      {/* ── Main ── */}
      <main id="main-content">
        <div className="container">
          {/* ── Hero + Search ── */}
          {(state.status === 'idle' || state.status === 'error') && (
            <section className="hero" aria-labelledby="hero-title">
              <p className="hero-eyebrow" aria-hidden="true">Ferramenta de Marketing</p>
              <h1 id="hero-title" className="hero-title">
                Analise{' '}
                <span className="gradient-text">Influenciadores</span>
                <br />
                em segundos
              </h1>
              <p className="hero-subtitle">
                Veja os 20 Reels mais recentes de qualquer perfil público do Instagram —
                views, likes, comentários, captions e muito mais.
              </p>

              <SearchBar
                onSearch={handleSearch}
                isLoading={false}
                initialUsername={currentUsername}
              />

              {state.status === 'error' && (
                <ErrorMessage error={state.error} onRetry={handleRetry} />
              )}

              {/* Stats decorativas */}
              {state.status === 'idle' && (
                <div className="stats-row" aria-hidden="true">
                  <div className="stat-item">
                    <div className="stat-value">20</div>
                    <div className="stat-label">Reels analisados</div>
                  </div>
                  <div className="stat-item">
                    <div className="stat-value">5</div>
                    <div className="stat-label">Métricas por Reel</div>
                  </div>
                  <div className="stat-item">
                    <div className="stat-value">0</div>
                    <div className="stat-label">Serviços pagos</div>
                  </div>
                  <div className="stat-item">
                    <div className="stat-value">100%</div>
                    <div className="stat-label">Dados públicos</div>
                  </div>
                </div>
              )}
            </section>
          )}

          {/* ── Loading ── */}
          {state.status === 'loading' && (
            <LoadingState username={state.username} />
          )}

          {/* ── Search inline (no modo success/loading, mostra header compacto) ── */}
          {state.status === 'loading' && (
            <div style={{ display: 'none' }}>
              {/* Search bar desabilitada durante loading */}
            </div>
          )}

          {/* ── Results ── */}
          {state.status === 'success' && (
            <>
              {/* Mini search bar para nova busca */}
              <div style={{ marginTop: 32 }}>
                <SearchBar
                  onSearch={handleSearch}
                  isLoading={false}
                  initialUsername=""
                />
              </div>
              <ReelGrid data={state.data} />
            </>
          )}
        </div>
      </main>

      {/* ── Footer ── */}
      <footer className="footer" role="contentinfo">
        <div className="container">
          <p>
            ViewX — Análise de Influenciadores Instagram &nbsp;·&nbsp;
            Dados públicos apenas &nbsp;·&nbsp;
            <span style={{ color: 'var(--text-brand)' }}>Feito com FastAPI + Next.js</span>
          </p>
        </div>
      </footer>
    </>
  )
}
