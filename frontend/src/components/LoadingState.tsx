'use client'

import { useEffect, useState } from 'react'

interface LoadingStateProps {
  username: string
}

const STEPS = [
  'Conectando ao Instagram...',
  'Verificando perfil público...',
  'Extraindo Reels recentes...',
  'Coletando métricas...',
  'Processando dados...',
]

export default function LoadingState({ username }: LoadingStateProps) {
  const [currentStep, setCurrentStep] = useState(0)
  const [elapsed, setElapsed] = useState(0)

  useEffect(() => {
    // Avança os steps a cada ~3.5s
    const stepInterval = setInterval(() => {
      setCurrentStep(prev => Math.min(prev + 1, STEPS.length - 1))
    }, 3500)

    // Conta segundos decorridos
    const elapsedInterval = setInterval(() => {
      setElapsed(prev => prev + 1)
    }, 1000)

    return () => {
      clearInterval(stepInterval)
      clearInterval(elapsedInterval)
    }
  }, [])

  return (
    <div className="loading-container" role="status" aria-live="polite">
      <div className="spinner-ring" aria-hidden="true" />

      <div style={{ textAlign: 'center' }}>
        <p className="loading-title">
          Buscando Reels de{' '}
          <span style={{ color: 'var(--text-brand)' }}>@{username}</span>
        </p>
        <p className="loading-subtitle">
          O Instagram pode demorar até 60 segundos. Por favor aguarde.
        </p>
      </div>

      <div className="loading-steps">
        {STEPS.map((step, i) => {
          const isDone = i < currentStep
          const isActive = i === currentStep
          return (
            <div
              key={step}
              className={`loading-step ${isDone ? 'done' : ''} ${isActive ? 'active' : ''}`}
            >
              <span className="step-dot" aria-hidden="true" />
              <span>{isDone ? '✓ ' : ''}{step}</span>
            </div>
          )
        })}
      </div>

      {elapsed > 10 && (
        <p style={{ fontSize: 12, color: 'var(--text-muted)', marginTop: 8 }}>
          ⏱ {elapsed}s decorridos — o scraper está trabalhando...
        </p>
      )}
    </div>
  )
}
