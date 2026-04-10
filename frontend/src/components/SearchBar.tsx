'use client'

import { useState, useRef, useEffect } from 'react'

interface SearchBarProps {
  onSearch: (username: string) => void
  isLoading: boolean
  initialUsername?: string
}

export default function SearchBar({ onSearch, isLoading, initialUsername = '' }: SearchBarProps) {
  const [value, setValue] = useState(initialUsername)
  const [error, setError] = useState('')
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    inputRef.current?.focus()
  }, [])

  function validate(username: string): string {
    const clean = username.trim().replace(/^@/, '')
    if (!clean) return 'Digite um username do Instagram.'
    if (!/^[a-zA-Z0-9_.]{1,30}$/.test(clean)) {
      return 'Username inválido. Use apenas letras, números, pontos e underscores.'
    }
    return ''
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    const clean = value.trim().replace(/^@/, '')
    const validationError = validate(clean)
    if (validationError) {
      setError(validationError)
      return
    }
    setError('')
    onSearch(clean)
  }

  function handleChange(e: React.ChangeEvent<HTMLInputElement>) {
    const val = e.target.value.replace(/^@/, '')
    setValue(val)
    if (error) setError(validate(val))
  }

  return (
    <div className="search-section">
      <form onSubmit={handleSubmit} className="search-form" id="search-form">
        <div className="search-input-wrapper">
          <span className="search-prefix">@</span>
          <input
            ref={inputRef}
            id="username-input"
            type="text"
            className="search-input"
            placeholder="username (ex: natgeo, nike)"
            value={value}
            onChange={handleChange}
            disabled={isLoading}
            autoComplete="off"
            autoCapitalize="none"
            spellCheck={false}
            maxLength={30}
          />
        </div>
        <button
          id="search-button"
          type="submit"
          className="search-button"
          disabled={isLoading || !value.trim()}
        >
          {isLoading ? (
            <span style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <span
                style={{
                  width: 16, height: 16, borderRadius: '50%',
                  border: '2px solid rgba(255,255,255,0.3)',
                  borderTopColor: 'white',
                  animation: 'spin 0.7s linear infinite',
                  display: 'inline-block',
                }}
              />
              Buscando...
            </span>
          ) : 'Analisar'}
        </button>
      </form>

      {error && (
        <p
          id="search-error"
          style={{ marginTop: 10, fontSize: 13, color: 'var(--error-color)', paddingLeft: 4 }}
          role="alert"
        >
          {error}
        </p>
      )}
    </div>
  )
}
