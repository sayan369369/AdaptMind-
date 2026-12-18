import { useState } from 'react'

type Theme = 'light' | 'dark'

export default function ThemeSwitch() {
  const [theme, setTheme] = useState<Theme>(() =>
    document.documentElement.dataset.theme === 'light' ? 'light' : 'dark'
  )

  function choose(next: Theme) {
    document.documentElement.dataset.theme = next
    setTheme(next)
    try {
      localStorage.setItem('interview.theme', next)
    } catch {
      // The switch still works in browsers that block local storage.
    }
  }

  return (
    <div role="group" aria-label="Color theme" className="theme-switch">
      <button type="button" aria-pressed={theme === 'light'} onClick={() => choose('light')}>
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <circle cx="12" cy="12" r="4" />
          <path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5" />
        </svg>
        Light
      </button>
      <button type="button" aria-pressed={theme === 'dark'} onClick={() => choose('dark')}>
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M20.6 14.1A9 9 0 0 1 9.9 3.4a9 9 0 1 0 10.7 10.7Z" />
        </svg>
        Dark
      </button>
    </div>
  )
}
