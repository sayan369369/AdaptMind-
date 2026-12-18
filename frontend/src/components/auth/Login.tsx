import { useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import { api } from '../../services/api'
import Container from '../ui/Container'

export default function Login({ onSuccess }: { onSuccess: () => void }) {
  const [password, setPassword] = useState('')
  const login = useMutation({
    mutationFn: (pwd: string) => api.login(pwd),
    onSuccess: () => onSuccess(),
  })

  return (
    <div className="mx-auto my-auto w-full max-w-lg px-4 pb-16">
      <Container>
        <div className="mb-5 flex h-12 w-12 items-center justify-center rounded-xl bg-success-soft text-success">
          <svg aria-hidden="true" width="30" height="30" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
            <path d="M2 12h5l3-8 4 16 3-8h5" />
          </svg>
        </div>
        <h1 className="text-2xl leading-tight font-semibold tracking-tight text-ink sm:text-3xl">Structured Clinical Interview and Assessment</h1>
        <form className="space-y-4 pt-2" onSubmit={event => {
          event.preventDefault()
          if (!login.isPending) login.mutate(password)
        }}>
          <label className="block text-sm font-medium" htmlFor="password">Application password</label>
          <input
            id="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            type="password"
            className="block min-h-12 w-full rounded-lg border px-3 py-2"
            placeholder="Enter your password"
          />
          <button
            type="submit"
            className="min-h-12 w-full rounded-lg bg-primary px-3 py-2 font-semibold text-on-primary shadow-sm transition hover:bg-primary-hover disabled:opacity-50"
            disabled={login.isPending}
          >
            {login.isPending ? 'Checking...' : 'Access Application'}
          </button>
          {login.isError && <p role="alert" className="text-sm text-danger">Invalid password or server error.</p>}
        </form>
        <p className="border-t border-line pt-4 text-sm text-muted">Synthetic data only &middot; Clinician supervision required</p>
      </Container>
    </div>
  )
}



