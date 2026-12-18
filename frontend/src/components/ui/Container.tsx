import type { ReactNode } from 'react'

export default function Container({ children }: { children: ReactNode }) {
  return (
    <div className="mx-auto w-full max-w-3xl space-y-4 rounded-2xl border border-line bg-panel p-5 shadow-xl md:p-8">
      {children}
    </div>
  )
}



