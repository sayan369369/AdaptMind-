import { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import type { ModuleInfo } from '../services/types'
import { api, http } from '../services/api'
import ModelConfiguration from './ModelConfiguration'
import Login from '../components/auth/Login'
import Interview from '../components/interview/Interview'
import Sidebar from '../components/app/Sidebar'
import LandingScreen from '../components/app/LandingScreen'
import ThemeSwitch from '../components/ui/ThemeSwitch'

export default function App() {
  const [configurationAgent, setConfigurationAgent] = useState<string | null>(null)
  const [authed, setAuthed] = useState(false)
  const [selected, setSelected] = useState<ModuleInfo | null>(null)
  const [activeModule, setActiveModule] = useState<ModuleInfo | null>(null)
  const [sessionKey, setSessionKey] = useState(0)
  const [started, setStarted] = useState(false)
  const [sidebarOpen, setSidebarOpen] = useState(true)

  const { data: configuration } = useQuery({
    queryKey: ['mode'],
    queryFn: () => http<{ mock: boolean }>('/model-config'),
    enabled: authed,
  })

  const { data: modules, isLoading, isError } = useQuery({
    queryKey: ['modules'],
    queryFn: api.listModules,
    enabled: authed,
  })

  useEffect(() => {
    if (modules && modules.length > 0 && !selected) {
      setSelected(modules[0])
    }
  }, [modules, selected])

  const onStartReset = () => {
    if (selected) {
      setConfigurationAgent(null)
      setActiveModule(selected)
      setStarted(true)
      setSessionKey((k) => k + 1)
    }
  }

  const sidebar = (
    <Sidebar
      open={sidebarOpen}
      modules={modules}
      selected={selected}
      onSelect={(m) => setSelected(m)}
      isLoading={isLoading}
      isError={isError}
      onStartReset={onStartReset}
      onCollapse={() => setSidebarOpen(false)}
      onConfigure={() => setConfigurationAgent('default')}
    />
  )

  if (!authed) return (
    <main className="login-page flex min-h-dvh flex-col">
      <div className="flex justify-end p-4 sm:p-6"><ThemeSwitch /></div>
      <Login onSuccess={() => setAuthed(true)} />
    </main>
  )

  return (
    <div className="min-h-screen w-full">
      {sidebar}
      {!sidebarOpen && (
        <button
          aria-label="Expand sidebar"
          title="Expand sidebar"
          onClick={() => setSidebarOpen(true)}
          className="fixed left-4 top-4 z-20 inline-flex h-9 w-9 items-center justify-center rounded-md border border-line bg-panel text-body shadow-sm transition-all duration-300 hover:bg-subtle"
        >
          <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="m9 18 6-6-6-6" />
          </svg>
        </button>
      )}
      <div className={sidebarOpen ? 'lg:pl-80' : ''}>
        <header className={`mb-6 flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-4 sm:px-7 ${sidebarOpen ? '' : 'pl-16 sm:pl-16'}`}>
          <p className="order-last w-full text-sm text-muted sm:order-first sm:w-auto sm:flex-1">
            {configuration && <strong className="block text-success">{configuration.mock ? 'Offline mock mode' : 'Live provider mode'}</strong>}
            Research screening &middot; synthetic data only &middot; clinician supervision required
          </p>
          <div className="ml-auto"><ThemeSwitch /></div>
        </header>
        <main className="mx-auto max-w-4xl px-4 pb-8 sm:px-7">
          {configurationAgent && <>
            <button className="mb-3 font-medium text-success" onClick={() => setConfigurationAgent(null)}>Back to interview</button>
            <ModelConfiguration key={configurationAgent} initialAgent={configurationAgent} />
          </>}
          <div className="mx-auto max-w-3xl" hidden={configurationAgent !== null}>
            {!started ? <LandingScreen /> : activeModule && (
              <Interview key={sessionKey} modulePath={activeModule.path} onConfigure={setConfigurationAgent} />
            )}
          </div>
        </main>
      </div>
    </div>
  )
}
