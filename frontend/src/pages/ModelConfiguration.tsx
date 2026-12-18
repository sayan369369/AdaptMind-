import { useCallback, useEffect, useState } from 'react'
import { agentNames, http } from '../services/api'

type Settings = Record<string, string | number | null>
type AgentSettings = { effective: Settings; overrides: Settings; has_api_key: boolean; sources?: Record<string, string> }
type Configuration = { agents: Record<string, AgentSettings>; mock: boolean }
const agents: Record<string, string> = { ...agentNames, navigator: 'Navigator (BMI inference only)' }
const fields: [string, string, string][] = [
  ['base_url', 'API base URL (including version path)', 'url'], ['model', 'Model ID', 'text'],
  ['temperature', 'Temperature (blank: provider default)', 'number'], ['max_tokens', 'Maximum tokens', 'number'],
  ['timeout', 'Request timeout in seconds', 'number'], ['max_retries', 'Maximum retries', 'number'],
  ['api_version', 'API version header (Anthropic only)', 'text'],
]

export default function ModelConfiguration({ initialAgent = 'default' }: { initialAgent?: string }) {
  const [data, setData] = useState<Configuration | null>(null)
  const [agent, setAgent] = useState(initialAgent)
  const [form, setForm] = useState<Settings>({})
  const [apiKey, setApiKey] = useState('')
  const [clearKey, setClearKey] = useState(false)
  const [models, setModels] = useState<string[]>([])
  const [modelFilter, setModelFilter] = useState('')
  const [authorized, setAuthorized] = useState(false)
  const [busy, setBusy] = useState(false)
  const [status, setStatus] = useState('')
  const [loadError, setLoadError] = useState('')
  const refresh = useCallback(async () => setData(await http<Configuration>('/model-config')), [])
  const load = useCallback(() => {
    setLoadError('')
    refresh().catch(error => setLoadError(error instanceof Error ? error.message : 'Settings request failed'))
  }, [refresh])
  useEffect(() => { load() }, [load])
  useEffect(() => {
    setForm(data?.agents[agent].overrides || {})
    setApiKey(''); setClearKey(false)
  }, [agent, data])
  useEffect(() => { setModels([]); setModelFilter(''); setStatus(''); setAuthorized(false) }, [agent])
  const update = (key: string, value: string, numeric = false) => {
    setStatus('')
    if (key === 'base_url' || key === 'provider') { setModels([]); setModelFilter(''); setAuthorized(false) }
    setForm(f => ({ ...f, [key]: value === '' ? null : numeric ? Number(value) : value }))
  }
  const save = async () => {
    const settings: Settings = { ...form }
    if (apiKey) settings.api_key = apiKey
    else if (clearKey) settings.api_key = null
    await http(`/model-config/${agent}`, { method: 'PUT', body: JSON.stringify(settings) })
    setApiKey(''); setClearKey(false)
  }
  const run = async (action: 'save' | 'models' | 'test') => {
    setBusy(true); setStatus('')
    let saved = false
    try {
      await save()
      saved = true
      await refresh()
      if (action === 'save') { setStatus('Configuration saved securely. Changes apply to subsequent calls.') }
      if (action === 'models') {
        const result = await http<{ models: string[]; message?: string }>(`/model-config/${agent}/models`, { method: 'POST', body: JSON.stringify({ authorize_live: authorized }) })
        setModels(result.models); setStatus(result.message || `${result.models.length} models returned. Select one or enter an ID manually.`)
      }
      if (action === 'test') {
        const result = await http<{ message: string }>(`/model-config/${agent}/test`, { method: 'POST', body: JSON.stringify({ authorize_live: authorized }) })
        setStatus(result.message)
      }
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Request failed'
      const prefix = saved ? `${agents[agent]} settings saved. ` : ''
      const hint = message.includes('HTTP 429')
        ? ' Avoid repeated tests. Check the provider’s request limits and daily quota before retrying.'
        : ''
      setStatus(prefix + message + hint)
    }
    finally { setBusy(false) }
  }
  const effective = data?.agents[agent].effective || {}
  const sources = data?.agents[agent].sources
  const selectedModel = String(form.model ?? effective.model ?? '').trim()
  const unlisted = models.length > 0 && selectedModel !== '' && !models.includes(selectedModel)
  const otherUnlisted = models.length ? Object.entries(data?.agents ?? {}).filter(([name, { effective: other }]) =>
    name !== agent && other.provider === effective.provider && other.base_url === effective.base_url &&
    other.model && !models.includes(String(other.model))
  ) : []
  const query = modelFilter.trim().toLowerCase()
  const matches = models.filter(id => id.toLowerCase().includes(query))
  const select = (key: string, label: string, options: [string, string][]) => (
    <label className="block space-y-1" key={key}><span>{label}</span>
      <select value={String(form[key] ?? '')} onChange={e => update(key, e.target.value)} className="w-full rounded border p-2">
        <option value="">Inherit ({String(effective[key] ?? 'unset')})</option>
        {options.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
      </select>
    </label>
  )
  return <section className="mx-auto max-w-3xl space-y-5 rounded-2xl border border-line bg-panel p-5 shadow-xl sm:p-8">
    <h1 className="text-2xl font-semibold">Model Configuration</h1>
    <p>Configure each agent or shared defaults. Empty overrides inherit environment settings and shared defaults. No model is selected automatically.</p>
    {loadError ? (
      <div role="alert" className="space-y-2 rounded border border-danger-line bg-danger-soft p-3 text-danger">
        <p className="font-semibold">Could not load settings</p>
        <p>{loadError}</p>
        <p>After editing .env, restart the backend and sign in again.</p>
        <button className="rounded border border-danger-line px-3 py-1" onClick={load}>Retry</button>
      </div>
    ) : <p className="rounded border p-3">{!data ? 'Loading settings...' : data.mock ? 'Offline mock mode. No provider requests are sent. To enable live calls, set MOCK_LLM=false on the backend and restart after configuring credentials.' : 'Live mode. Screening sends redacted prompts to your configured providers. Use synthetic data and clinician supervision.'}</p>}
    {data && <fieldset disabled={busy} className="min-w-0 space-y-4">
      <label className="block">Agent<select className="mt-1 w-full rounded border p-2" value={agent} onChange={e => setAgent(e.target.value)}>{Object.entries(agents).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
      {sources && <div className="space-y-2 rounded-lg border border-line bg-subtle p-4 text-sm">
        <h2 className="font-semibold">Active configuration</h2>
        {['model', 'base_url', 'api_key', 'provider', 'token_parameter', 'structured_output'].map(key =>
          <div key={key} className="grid gap-1 sm:grid-cols-[9rem_1fr]">
            <span className="font-medium">{key.replaceAll('_', ' ')}</span>
            <div className="break-all">
              <code>{key === 'api_key' ? (data.agents[agent].has_api_key ? 'Configured' : 'Unset') : effective[key] || 'Unset'}</code>
              <span className="ml-2 text-muted">from {sources[key]}</span>
            </div>
          </div>)}
        {agent !== 'default' && data.agents[agent].overrides.model && <p>
          The saved model takes priority over environment settings. Clear the Model ID field and save to inherit again.
        </p>}
      </div>}
      {agent === 'navigator' && <p>Question branching and clinical rules remain deterministic. This configuration is used only for the existing BMI inference helper.</p>}
      {agent === 'safety' && <p>The connectivity test runs the full safety prompt on a fictional answer. It consumes the provider's token allowance in live mode. A successful test cannot clear a halted session.</p>}
      {select('provider', 'API protocol / provider adapter', [['openai_compatible', 'OpenAI-compatible (custom provider URL)'], ['anthropic', 'Anthropic Messages']])}
      <p className="text-sm text-muted">An inherited or saved key is sent to the effective endpoint. Enter a separate key when changing providers.</p>
      <label className="block">API key<input className="mt-1 w-full rounded border p-2" type="password" autoComplete="new-password" value={apiKey} onChange={e => setApiKey(e.target.value)} placeholder={data?.agents[agent].has_api_key ? 'Configured; leave blank to keep it' : 'No key configured'} /></label>
      <label className="flex gap-2"><input type="checkbox" checked={clearKey} onChange={e => setClearKey(e.target.checked)} />Clear the saved key override and inherit</label>
      <div className="grid gap-4 md:grid-cols-2">{fields.map(([key, label, type]) => <label key={key} className="block">{label}<input className="mt-1 w-full rounded border p-2" type={type} step="any" list={key === 'model' ? 'provider-models' : undefined} value={form[key] ?? ''} placeholder={`Effective: ${effective[key] ?? 'unset'}`} onChange={e => update(key, e.target.value, type === 'number')} /></label>)}</div>
      <datalist id="provider-models">{models.map(model => <option key={model} value={model} />)}</datalist>
      {models.length > 0 && (
        <div className="space-y-3 rounded-lg border border-line bg-subtle p-4">
          <label className="block">Filter models
            <input type="search" className="mt-1 w-full rounded border bg-field p-2"
              placeholder="Search by part of an ID, such as :free" value={modelFilter}
              onChange={e => setModelFilter(e.target.value)} />
          </label>
          <label className="block">Available models
            <span className="ml-2 text-sm text-muted" aria-live="polite">{matches.length} of {models.length}</span>
            <select className="mt-1 w-full rounded border bg-field p-2" disabled={!matches.length}
              value={matches.includes(selectedModel) ? selectedModel : ''}
              onChange={e => update('model', e.target.value)}>
              <option value="" disabled>{matches.length ? 'Select a model' : 'No matches. Try another filter.'}</option>
              {matches.map(model => <option key={model} value={model}>{model}</option>)}
            </select>
          </label>
          <p className="break-all text-sm">Selected ID <code>{selectedModel || 'None'}</code></p>
        </div>
      )}
      {unlisted && <p role="alert" className="rounded border border-warning-line bg-warning-soft p-3 text-warning">
        The provider did not list <code className="break-all">{selectedModel}</code>. Filtering keeps the current ID. Choose a replacement under Available models, then click Save and test connectivity.
      </p>}
      {otherUnlisted.length > 0 && <aside className="rounded border border-warning-line bg-warning-soft p-3 text-warning">
        <p className="font-semibold">Other settings to check at this endpoint</p>
        <p>This catalog also omits the following IDs. Access can vary by API key. Check each agent separately.</p>
        <ul className="mt-2 list-inside list-disc">
          {otherUnlisted.map(([name, settings]) => <li key={name}>{agents[name]} · <code className="break-all">{settings.effective.model}</code></li>)}
        </ul>
      </aside>}
      {select('structured_output', 'Structured output mode', [['prompt_json', 'Prompted JSON with local validation'], ['json_schema', 'Native strict JSON schema (compatible API)'], ['json_object', 'JSON object mode (compatible API)'], ['tools', 'Forced tool output (Anthropic)']])}
      {select('token_parameter', 'Maximum-token parameter (compatible API)', [['max_tokens', 'max_tokens'], ['max_completion_tokens', 'max_completion_tokens']])}
      {!data?.mock && <label className="flex gap-2"><input type="checkbox" checked={authorized} onChange={e => setAuthorized(e.target.checked)} />I authorize model discovery and synthetic connectivity requests to this configured provider.</label>}
      <div className="flex flex-wrap gap-3">
        <button className="rounded bg-primary hover:bg-primary-hover px-4 py-2 text-on-primary" onClick={() => run('save')}>Save configuration</button>
        <button className="rounded border px-4 py-2 disabled:opacity-50" disabled={!data?.mock && !authorized} onClick={() => run('models')}>Save and fetch models</button>
        <button className="rounded border px-4 py-2 disabled:opacity-50" disabled={!data?.mock && !authorized} onClick={() => run('test')}>Save and test connectivity</button>
      </div>
    </fieldset>}
    <p role="status" className="whitespace-pre-wrap">{busy ? 'Working…' : status}</p>
    <p className="text-sm text-muted">Keys are encrypted on the backend and never returned to this page. A successful probe checks protocol compatibility; it does not validate clinical accuracy.</p>
  </section>
}
