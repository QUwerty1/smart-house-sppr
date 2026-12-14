export interface Device {
  id: string
  home_id?: string
  name: string
  type: string
  critical?: boolean
  mode?: string
  available?: boolean
  capabilities?: string[]
  settings?: Record<string, unknown>
  [key: string]: unknown
}

export interface Home {
  id: string
  name: string
  rooms: Array<{ id: string; name: string }>
  devices: Device[]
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

const API_URL = import.meta.env.VITE_API_URL ?? '/api'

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
  updateHome: (homeId: string, name: string) => request<Home>(`/homes/${homeId}`, { method: 'PATCH', body: JSON.stringify({ name }) }),
  deleteHome: (homeId: string) => request<{ deleted: boolean; id: string }>(`/homes/${homeId}`, { method: 'DELETE' }),
  addDevice: (homeId: string, device: Pick<Device, 'name' | 'type'>) => request<Device>(`/homes/${homeId}/devices`, {
    method: 'POST',
    body: JSON.stringify(device),
  }),
  updateDevice: (deviceId: string, device: Partial<Device>) => request<Device>(`/devices/${deviceId}`, {
    method: 'PATCH',
    body: JSON.stringify(device),
  }),
  deleteDevice: (deviceId: string) => request<{ deleted: boolean; id: string }>(`/devices/${deviceId}`, {
    method: 'DELETE',
  }),

  consult: (homeId: string, mode: string, facts: Record<string, unknown>, targetKwh: number | null = null) => request<Consultation>('/consultations', {
    method: 'POST',
    body: JSON.stringify({ home_id: homeId, mode, period: { start: new Date().toISOString().slice(0, 10), end: new Date(Date.now() + 86400000).toISOString().slice(0, 10) }, facts, target_kwh: targetKwh }),
  }),

}
