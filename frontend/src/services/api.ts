export interface Home {
  id: string
  name: string
  rooms: Array<{ id: string; name: string }>
  devices: Array<Record<string, unknown>>
  preferences: Record<string, unknown>
}

export interface Recommendation {
  id: string
  deviceId: string
  measureCode: string
  savingKwh: number | null
  estimateSource: string
  ruleIds: string[]
  explanation: string
}

export interface Consultation {
  consultationId: string
  rulesetVersion: number
  status: string
  mode: string
  recommendations: Recommendation[]
  trace: Array<{ stepId: string; ruleId: string; conclusion: string; explanation: string }>
}

const API_URL = import.meta.env.VITE_API_URL ?? 'http://127.0.0.1:8000/api'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
    ...init,
  })
  if (!response.ok) {
    const body = await response.json().catch(() => ({}))
    throw new Error(body.detail ?? `HTTP ${response.status}`)
  }
  return response.json() as Promise<T>
}

export const api = {
  homes: () => request<{ items: Home[] }>('/homes'),
  createHome: (name: string) => request<Home>('/homes', { method: 'POST', body: JSON.stringify({ name }) }),
  rules: () => request<{ items: Array<Record<string, unknown>>; rulesetVersion: number }>('/rules'),
  rulesets: () => request<{ items: Array<{ version: number; count: number }> }>('/rulesets'),
  consultations: () => request<{ items: Consultation[] }>('/consultations'),
  consult: (homeId: string, mode: string, facts: Record<string, unknown>) => request<Consultation>('/consultations', {
    method: 'POST',
    body: JSON.stringify({ home_id: homeId, mode, period: { start: new Date().toISOString().slice(0, 10), end: new Date().toISOString().slice(0, 10) }, facts }),
  }),
  publish: () => request<{ version: number; count: number }>("/rulesets/publish", { method: "POST" }),
  addRule: (rule: Record<string, unknown>) => request<Record<string, unknown>>("/rules", { method: "POST", body: JSON.stringify(rule) }),
}
