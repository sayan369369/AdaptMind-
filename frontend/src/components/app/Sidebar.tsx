import type { ModuleInfo } from '../../services/types'

type SidebarProps = {
  open: boolean
  modules?: ModuleInfo[]
  selected: ModuleInfo | null
  onSelect: (m: ModuleInfo | null) => void
  isLoading: boolean
  isError: boolean
  onStartReset: () => void
  onConfigure: () => void
  onCollapse: () => void
}

export default function Sidebar({ open, modules, selected, onSelect, isLoading, isError, onStartReset, onCollapse, onConfigure }: SidebarProps) {
  return (
    <aside hidden={!open} className="relative flex flex-col justify-between gap-4 border-b border-line bg-panel p-4 lg:fixed lg:inset-y-0 lg:left-0 lg:z-10 lg:w-80 lg:overflow-auto lg:border-r lg:border-b-0">
      <button aria-label="Collapse sidebar" title="Collapse sidebar" onClick={onCollapse} className="absolute right-4 top-4 inline-flex h-9 w-9 items-center justify-center rounded-md border border-line bg-panel text-body shadow-sm hover:bg-subtle">
        <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="m15 18-6-6 6-6" />
        </svg>
      </button>
      <div className="space-y-4">
        <div className="flex items-center justify-between text-ink">
          <h2 className="text-lg font-semibold">Setup</h2>
        </div>

        <div className="space-y-2">
          <label className="text-sm font-medium text-body">Select module</label>
          <div className="relative">
            <select className="w-full appearance-none rounded-md border border-edge bg-field px-3 pr-9 py-2 text-sm text-ink outline-none focus:border-focus" disabled={isLoading || isError || !modules} value={selected?.path || ''} onChange={(e) => onSelect(modules?.find((x) => x.path === e.target.value) || null)}>
              {modules?.map((m) => (
                <option key={m.path} value={m.path}>
                  {m.displayText}
                </option>
              ))}
            </select>
            <svg className="pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="m6 9 6 6 6-6" />
            </svg>
          </div>
        </div>

        <button onClick={onConfigure} className="w-full rounded-md border border-edge px-3 py-2">Model Configuration</button>
        <button onClick={onStartReset} className="w-full rounded-md bg-primary px-3 py-2 text-on-primary shadow-sm transition hover:bg-primary-hover disabled:opacity-50 cursor-pointer" disabled={!selected}>
          Start / Reset Interview
        </button>
      </div>

      <div className="text-xs text-muted">
        Give feedback: <a className="underline" href="https://docs.google.com/forms/d/1kwnEcoh_XnVidUVthPu66d3Wr2w8beN3ywQ8NvkLmMQ/edit" target="_blank" rel="noreferrer">Feedback Form</a>
      </div>
    </aside>
  )
}


