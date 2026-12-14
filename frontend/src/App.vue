<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import InferenceTrace from './components/InferenceTrace.vue'
import RecommendationCard from './components/RecommendationCard.vue'

import { api, type Consultation, type Device, type Home } from './services/api'

type View = 'consultation' | 'devices'

type DeviceForm = {
  name: string
  type: string
  mode: string
  available: 'unknown' | 'true' | 'false'
  capabilities: string[]
  powerW: string
}

const activeView = ref<View>('consultation')
const homes = ref<Home[]>([])
const selectedHome = ref<Home | null>(null)
const mode = ref('analysis')
const targetKwh = ref<number | null>(null)
const current = ref<Consultation | null>(null)
const loading = ref(false)
const error = ref('')
const deviceForm = ref({ name: '', type: 'other' })
const homeForm = ref({ name: '' })
const editingDevice = ref<Device | null>(null)
const editingForm = ref<DeviceForm | null>(null)
const editingHome = ref<Home | null>(null)
const editingHomeName = ref('')
const deviceSaving = ref(false)
const homeSaving = ref(false)
const expandedHomeIds = ref<Set<string>>(new Set())

const deviceTypes: Record<string, string> = {
  air_conditioner: 'Кондиционер',
  heating: 'Отопление',
  lighting: 'Освещение',
  water_heater: 'Водонагреватель',
  refrigerator: 'Холодильник',
  other: 'Другое',
}
const deviceModes = ['off', 'normal', 'eco', 'sleep', 'auto', 'boost']
const deviceCapabilities: Record<string, string> = {
  eco: 'ECO-режим',
  remote_control: 'Удалённое управление',
  sleep_mode: 'Спящий режим',
  screen_off: 'Автоотключение экрана',
  dimming: 'Регулировка яркости',
}
const modeLabels: Record<string, string> = { analysis: 'Анализ', balanced: 'Баланс', target: 'Цель' }
const activeRecommendations = computed(() => current.value?.recommendations ?? [])
const selectedHomeId = computed(() => selectedHome.value?.id ?? '')
const editingCapabilityOptions = computed(() => {
  const options = { ...deviceCapabilities }
  for (const code of editingForm.value?.capabilities ?? []) {
    if (!options[code]) options[code] = code
  }
  return options
})

async function load() {
  try {
    const response = await api.homes()
    homes.value = response.items
    selectedHome.value = homes.value[0] ?? null
    if (selectedHome.value) expandedHomeIds.value = new Set([selectedHome.value.id])
  } catch (cause) {
    error.value = cause instanceof TypeError
      ? 'Не удалось подключиться к серверу. Запустите backend на порту 8000.'
      : cause instanceof Error ? cause.message : 'Не удалось загрузить данные'
  }
}

function selectHome(homeId: string) {
  selectedHome.value = homes.value.find((home) => home.id === homeId) ?? null
  current.value = null
  error.value = ''
}

function factsForSelectedHome(home: Home): Record<string, unknown> {
  const facts: Record<string, Record<string, unknown>> = {}
  for (const room of home.rooms) {
    const roomFacts = (room as { facts?: Record<string, unknown> }).facts
    if (roomFacts) facts.RoomContext = { ...(facts.RoomContext ?? {}), ...roomFacts }
  }
  for (const device of home.devices) {
    const item = device as Record<string, unknown>
    const deviceFacts = (item.facts as Record<string, unknown> | undefined) ?? {}
    facts.DeviceContext = { ...(facts.DeviceContext ?? {}), ...deviceFacts }
    if (typeof item.mode === 'string' && !('device.mode' in facts.DeviceContext)) {
      facts.DeviceContext['device.mode'] = item.mode
    }
    if (Array.isArray(item.capabilities) && item.capabilities.length && !('device.capabilities' in facts.DeviceContext)) {
      facts.DeviceContext['device.capabilities'] = item.capabilities[0]
    }
    if (item.settings && typeof item.settings === 'object') {
      const settings = item.settings as Record<string, unknown>
      if ('device.settings' in settings) facts.DeviceContext['device.settings'] = settings['device.settings']
    }
  }
  if (typeof home.preferences.comfort === 'string') {
    facts.Preference = { 'preference.comfort': home.preferences.comfort }
  }
  return facts
}

function resetDeviceForm() {
  deviceForm.value = { name: '', type: 'other' }
}

function openEditHome(home: Home) {
  editingHome.value = home
  editingHomeName.value = home.name
  error.value = ''
}

function closeEditHome() {
  if (!homeSaving.value) {
    editingHome.value = null
    editingHomeName.value = ''
  }
}

async function saveEditedHome() {
  if (!editingHome.value || !editingHomeName.value.trim()) {
    error.value = 'Укажите название дома'
    return
  }
  homeSaving.value = true
  error.value = ''
  try {
    const saved = await api.updateHome(editingHome.value.id, editingHomeName.value.trim())
    const index = homes.value.findIndex((home) => home.id === saved.id)
    if (index >= 0) homes.value[index] = saved
    if (selectedHome.value?.id === saved.id) selectedHome.value = saved
    closeEditHome()
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : 'Не удалось изменить дом'
  } finally {
    homeSaving.value = false
  }
}

async function addHome() {
  if (!homeForm.value.name.trim()) {
    error.value = 'Укажите название дома'
    return
  }
  homeSaving.value = true
  error.value = ''
  try {
    const home = await api.createHome(homeForm.value.name.trim())
    homes.value.push(home)
    homeForm.value.name = ''
    selectedHome.value = home
    expandedHomeIds.value = new Set([...expandedHomeIds.value, home.id])
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : 'Не удалось добавить дом'
  } finally {
    homeSaving.value = false
  }
}

async function removeHome(home: Home) {
  if (!window.confirm(`Удалить дом «${home.name}» и все его устройства?`)) return
  error.value = ''
  try {
    await api.deleteHome(home.id)
    homes.value = homes.value.filter((item) => item.id !== home.id)
    const nextExpanded = new Set(expandedHomeIds.value)
    nextExpanded.delete(home.id)
    expandedHomeIds.value = nextExpanded
    if (selectedHome.value?.id === home.id) {
      selectedHome.value = homes.value[0] ?? null
      current.value = null
    }
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : 'Не удалось удалить дом'
  }
}

function toggleHome(homeId: string) {
  const next = new Set(expandedHomeIds.value)
  if (next.has(homeId)) next.delete(homeId)
  else next.add(homeId)
  expandedHomeIds.value = next
}

function showHomeDevices(home: Home) {
  selectedHome.value = home
  expandedHomeIds.value = new Set([...expandedHomeIds.value, home.id])
}

function openEditDevice(device: Device) {
  const settings = device.settings && typeof device.settings === 'object' ? device.settings as Record<string, unknown> : {}
  const capabilities = Array.isArray(device.capabilities) ? [...device.capabilities] : []
  editingDevice.value = device
  editingForm.value = {
    name: device.name,
    type: device.type,
    mode: typeof device.mode === 'string' ? device.mode : '',
    available: device.available === true ? 'true' : device.available === false ? 'false' : 'unknown',
    capabilities,
    powerW: typeof settings.power_w === 'number' ? String(settings.power_w) : '',
  }
  error.value = ''
}

function closeEditDevice() {
  if (!deviceSaving.value) {
    editingDevice.value = null
    editingForm.value = null
  }
}

function blockNonDigit(event: KeyboardEvent) {
  if (['e', 'E', '+', '-', '.', ','].includes(event.key)) event.preventDefault()
}

function sanitizePowerInput(event: Event) {
  if (!editingForm.value) return
  const input = event.target as HTMLInputElement
  const digitsOnly = input.value.replace(/\D/g, '')
  input.value = digitsOnly
  editingForm.value.powerW = digitsOnly
}

async function saveDevice(home: Home) {
  if (!deviceForm.value.name.trim()) {
    error.value = 'Укажите название устройства'
    return
  }
  deviceSaving.value = true
  error.value = ''
  try {
    const payload = { name: deviceForm.value.name.trim(), type: deviceForm.value.type }
    const saved = await api.addDevice(home.id, payload)
    home.devices.push(saved)
    resetDeviceForm()
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : 'Не удалось сохранить устройство'
  } finally {
    deviceSaving.value = false
  }
}

async function saveEditedDevice() {
  if (!editingDevice.value || !editingForm.value) return
  if (!editingForm.value.name.trim()) {
    error.value = 'Укажите название устройства'
    return
  }
  deviceSaving.value = true
  error.value = ''
  try {
    const previousSettings = editingDevice.value.settings && typeof editingDevice.value.settings === 'object'
      ? editingDevice.value.settings as Record<string, unknown>
      : {}
    const power = editingForm.value.powerW.trim()
    const settings = { ...previousSettings }
    if (power) settings.power_w = Number(power)
    else delete settings.power_w
    const capabilities = editingForm.value.capabilities.filter(Boolean)
    const available = editingForm.value.available === 'unknown' ? undefined : editingForm.value.available === 'true'
    const saved = await api.updateDevice(editingDevice.value.id, {
      name: editingForm.value.name.trim(),
      type: editingForm.value.type,
      mode: editingForm.value.mode.trim() || undefined,
      available,
      capabilities,
      settings,
    })
    const home = homes.value.find((item) => item.devices.some((device) => device.id === saved.id))
    const index = home?.devices.findIndex((device) => device.id === saved.id) ?? -1
    if (home && index >= 0) home.devices[index] = saved
    closeEditDevice()
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : 'Не удалось сохранить устройство'
  } finally {
    deviceSaving.value = false
  }
}

async function removeDevice(device: Device) {
  if (!window.confirm(`Удалить устройство «${device.name}»?`)) return
  error.value = ''
  try {
    await api.deleteDevice(device.id)
    const home = homes.value.find((item) => item.devices.some((item) => item.id === device.id))
    if (home) home.devices = home.devices.filter((item) => item.id !== device.id)
    if (editingDevice.value?.id === device.id) closeEditDevice()
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : 'Не удалось удалить устройство'
  }
}

async function runConsultation() {
  if (!selectedHome.value) {
    error.value = 'Нет доступного дома для анализа'
    return
  }
  loading.value = true
  error.value = ''
  try {
    current.value = await api.consult(
      selectedHome.value.id,
      mode.value,
      factsForSelectedHome(selectedHome.value),
      targetKwh.value,
    )
  } catch (cause) {
    error.value = cause instanceof TypeError
      ? 'Не удалось подключиться к серверу. Проверьте, что backend запущен.'
      : cause instanceof Error ? cause.message : 'Консультация завершилась ошибкой'
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<template>
  <main class="main-content consultation-page">
    <header class="topbar">
      <div class="brand"><span class="brand-mark">⌂</span><strong>СППР</strong></div>
      <nav class="top-navigation" aria-label="Основная навигация">
        <button :class="{ active: activeView === 'consultation' }" @click="activeView = 'consultation'">Консультация</button>
        <button :class="{ active: activeView === 'devices' }" @click="activeView = 'devices'">Устройства</button>
      </nav>
    </header>

    <div v-if="error" class="alert error">{{ error }}</div>

    <section v-if="activeView === 'consultation'" class="consultation-layout">
      <div class="section-card consultation-form">
        <span class="eyebrow">Параметры анализа</span>
        <h2>Выберите дом и режим</h2>
        <p class="muted">Система сформирует план энергосбережения на основе данных выбранного дома и цели.</p>
        <label class="field-label">Дом
          <select :value="selectedHomeId" :disabled="!homes.length" @change="selectHome(($event.target as HTMLSelectElement).value)">
            <option v-if="!homes.length" value="">Нет доступных домов</option>
            <option v-for="home in homes" :key="home.id" :value="home.id">{{ home.name }}</option>
          </select>
        </label>
        <div class="mode-selector">
          <button v-for="(label, key) in modeLabels" :key="key" :class="{ selected: mode === key }" @click="mode = key">
            {{ label }}
            <small>{{ key === 'analysis' ? 'Показать возможности' : key === 'balanced' ? 'Сохранить комфорт' : 'Достичь цели' }}</small>
          </button>
        </div>
        <label v-if="mode === 'target'" class="field-label">Целевая экономия, кВт·ч
          <input v-model.number="targetKwh" type="number" min="0" step="0.1" placeholder="Например, 20" />
        </label>
        <button class="button wide" :disabled="loading || !selectedHome" @click="runConsultation">
          {{ loading ? 'Анализируем…' : 'Запустить анализ' }}
        </button>
      </div>

      <div class="section-card result-panel">
        <div class="section-title">
          <div><span class="eyebrow">Результат</span><h2>Рекомендации</h2></div>
          <span v-if="current" class="status-pill">{{ current.status }}</span>
        </div>
        <div v-if="activeRecommendations.length" class="recommendations">
          <RecommendationCard v-for="item in activeRecommendations" :key="item.id" :recommendation="item" />
        </div>
        <div v-else class="empty-state"><span class="empty-icon">✦</span><p>{{ current ? 'Для выбранного дома подходящих рекомендаций не найдено.' : 'Запустите анализ, чтобы получить рекомендации.' }}</p></div>
      </div>

      <div class="section-card trace-panel">
        <div class="section-title"><h2>Объяснение результата</h2><span class="eyebrow">Логика вывода</span></div>
        <InferenceTrace :trace="current?.trace ?? []" />
      </div>
    </section>

    <section v-else class="devices-page">
      <div class="section-title devices-page-title">
        <div><span class="eyebrow">Дом и оборудование</span><h2>Устройства по домам</h2></div>
        <span class="home-count">{{ homes.length }} дома</span>
      </div>
      <div v-if="homes.length" class="home-cards">
        <article v-for="home in homes" :key="home.id" class="home-card section-card" :class="{ expanded: expandedHomeIds.has(home.id) }">
          <div class="home-card-header">
            <button class="home-card-toggle" @click="toggleHome(home.id)">
              <span class="home-icon">⌂</span>
              <span class="home-card-title"><strong>{{ home.name }}</strong><small>{{ home.devices.length }} устройств</small></span>
              <span class="home-chevron">{{ expandedHomeIds.has(home.id) ? '⌃' : '⌄' }}</span>
            </button>
            <div class="home-actions"><button class="text-button" @click="openEditHome(home)">Изменить</button><button class="text-button danger" @click="removeHome(home)">Удалить</button></div>
          </div>
          <div v-if="expandedHomeIds.has(home.id)" class="home-card-body">
            <div v-if="home.devices.length" class="device-list">
              <article v-for="device in home.devices" :key="device.id" class="device-row">
                <div class="device-icon">⌁</div>
                <div class="device-info"><strong>{{ device.name }}</strong><small>{{ deviceTypes[device.type] ?? device.type }}<span v-if="device.mode"> · {{ device.mode }}</span></small></div>
                <div class="device-actions"><button class="text-button" @click="openEditDevice(device)">Изменить</button><button class="text-button danger" @click="removeDevice(device)">Удалить</button></div>
              </article>
            </div>
            <div v-else class="empty-state compact">В этом доме пока нет устройств.</div>
            <div class="inline-device-form">
              <span class="eyebrow">Новое устройство</span>
              <div class="add-device-fields">
                <label class="field-label">Название<input v-model="deviceForm.name" type="text" placeholder="Например, Кондиционер" /></label>
                <label class="field-label">Тип<select v-model="deviceForm.type"><option v-for="(label, value) in deviceTypes" :key="value" :value="value">{{ label }}</option></select></label>
                <button class="button" :disabled="deviceSaving" @click="saveDevice(home)">{{ deviceSaving ? 'Сохраняем…' : 'Добавить устройство' }}</button>
              </div>
            </div>
          </div>
        </article>
      </div>
      <div v-else class="section-card empty-state">Нет доступных домов.</div>

      <div class="section-card add-home-card">
        <span class="eyebrow">Новый дом</span>
        <h2>Добавить дом</h2>
        <div class="add-home-fields">
          <label class="field-label">Название дома<input v-model="homeForm.name" type="text" placeholder="Например, Дача" /></label>
          <button class="button" :disabled="homeSaving" @click="addHome">{{ homeSaving ? 'Сохраняем…' : 'Добавить дом' }}</button>
        </div>
      </div>
    </section>

    <div v-if="editingHome" class="modal-backdrop" @click.self="closeEditHome">
      <section class="device-modal home-modal" role="dialog" aria-modal="true" aria-labelledby="home-modal-title">
        <div class="modal-header"><div><span class="eyebrow">Настройки дома</span><h2 id="home-modal-title">Изменить дом</h2></div><button class="modal-close" aria-label="Закрыть" @click="closeEditHome">×</button></div>
        <label class="field-label">Название дома<input v-model="editingHomeName" type="text" /></label>
        <div class="modal-actions"><button class="button secondary" :disabled="homeSaving" @click="closeEditHome">Отмена</button><button class="button" :disabled="homeSaving" @click="saveEditedHome">{{ homeSaving ? 'Сохраняем…' : 'Сохранить' }}</button></div>
      </section>
    </div>

    <div v-if="editingDevice && editingForm" class="modal-backdrop" @click.self="closeEditDevice">
      <section class="device-modal" role="dialog" aria-modal="true" aria-labelledby="device-modal-title">
        <div class="modal-header"><div><span class="eyebrow">Настройки устройства</span><h2 id="device-modal-title">{{ editingDevice.name }}</h2></div><button class="modal-close" aria-label="Закрыть" @click="closeEditDevice">×</button></div>
        <div class="modal-fields">
          <label class="field-label">Название<input v-model="editingForm.name" type="text" /></label>
          <label class="field-label">Тип<select v-model="editingForm.type"><option v-for="(label, value) in deviceTypes" :key="value" :value="value">{{ label }}</option></select></label>
          <label class="field-label">Режим работы<select v-model="editingForm.mode"><option value="">Не указан</option><option v-for="item in deviceModes" :key="item" :value="item">{{ item }}</option></select></label>
          <label class="field-label">Доступность<select v-model="editingForm.available"><option value="unknown">Неизвестно</option><option value="true">Доступно</option><option value="false">Недоступно</option></select></label>
          <label class="field-label">Возможности<select v-model="editingForm.capabilities" multiple size="5"><option v-for="(label, code) in editingCapabilityOptions" :key="code" :value="code">{{ label }}</option></select><small class="field-hint">Для выбора нескольких возможностей используйте Ctrl или Cmd</small></label>
          <label class="field-label">Мощность, Вт<input v-model="editingForm.powerW" type="number" inputmode="numeric" min="0" step="1" pattern="[0-9]*" placeholder="Например, 1200" @keydown="blockNonDigit" @input="sanitizePowerInput" /></label>
        </div>
        <div class="modal-actions"><button class="button secondary" :disabled="deviceSaving" @click="closeEditDevice">Отмена</button><button class="button" :disabled="deviceSaving" @click="saveEditedDevice">{{ deviceSaving ? 'Сохраняем…' : 'Сохранить' }}</button></div>
      </section>
    </div>
  </main>
</template>
