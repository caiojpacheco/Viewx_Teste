import type { Metadata } from 'next'
import { Inter } from 'next/font/google'
import './globals.css'

const inter = Inter({
  subsets: ['latin'],
  variable: '--font-inter',
})

export const metadata: Metadata = {
  title: 'ViewX — Análise de Influenciadores Instagram',
  description: 'Analise os Reels de qualquer perfil público do Instagram. Veja views, likes, comentários e muito mais.',
  keywords: ['instagram', 'reels', 'influenciadores', 'análise', 'métricas', 'marketing'],
  authors: [{ name: 'ViewX' }],
  openGraph: {
    title: 'ViewX — Análise de Influenciadores Instagram',
    description: 'Analise os Reels de qualquer perfil público do Instagram.',
    type: 'website',
  },
}

export default function RootLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return (
    <html lang="pt-BR" className={inter.variable}>
      <body>{children}</body>
    </html>
  )
}
