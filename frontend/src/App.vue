<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import InferenceTrace from './components/InferenceTrace.vue'
import RecommendationCard from './components/RecommendationCard.vue'
import RuleEditor from './components/RuleEditor.vue'
import { api, type Consultation, type Home } from './services/api'

const activeView = ref<'overview' | 'home' | 'consultation' | 'history' | 'knowledge'>('overview')
const homes = ref<Home[]>([])
const rules = ref<Array<Record<string, unknown>>>([])
const consultations = ref<Consultation[]>([])
const selectedHome = ref<Home | null>(null)
const mode = ref('analysis')
const current = ref<Consultation | null>(null)
const loading = ref(false)
const error = ref('')
const notice = ref('')

const modeLabels: Record<string, string> = { analysis: 'Анализ', balanced: 'Баланс', target: 'Цель' }
const activeRecommendations = computed(() => current.value?.recommendations ?? [])

async function load() {
  try {
    const [homeResponse, ruleResponse, consultationResponse] = await Promise.all([api.homes(), api.rules(), api.consultations()])
    homes.value = homeResponse.items
    rules.value = ruleResponse.items
    consultations.value = consultationResponse.items
    selectedHome.value = selectedHome.value ?? homes.value[0] ?? null
  } catch (cause) { error.value = cause instanceof Error ? cause.message : 'Не удалось загрузить данные' }
}

async function runConsultation() {
  if (!selectedHome.value) { error.value = 'Сначала добавьте дом'; return }
  loading.value = true; error.value = ''; notice.value = ''
  try {
    current.value = await api.consult(selectedHome.value.id, mode.value, { DeviceContext: { 'device.mode': 'normal', 'device.capabilities': 'eco' } })
    consultations.value = [current.value, ...consultations.value.filter(item => item.consultationId !== current.value?.consultationId)]
  } catch (cause) { error.value = cause instanceof Error ? cause.message : 'Консультация завершилась ошибкой' }
  finally { loading.value = false }
}

async function publish() {
  try { const result = await api.publish(); notice.value = `Опубликована версия ${result.version}`; await load() }
  catch (cause) { error.value = cause instanceof Error ? cause.message : 'Публикация не выполнена' }
}

async function addRule(rule: Record<string, unknown>) {
  try { await api.addRule(rule); notice.value = `Правило ${String(rule.id)} добавлено в черновик`; await load() }
  catch (cause) { error.value = cause instanceof Error ? cause.message : 'Правило не добавлено' }
}

onMounted(load)
</script>

<template>
  <div class="app-shell">
    <aside class="sidebar">
      <div class="brand"><span class="brand-mark">⌂</span><div><strong>ЭнергоДом</strong><small>СППР энергосбережения</small></div></div>
      <nav>
        <button :class="{ active: activeView === 'overview' }" @click="activeView = 'overview'">◈ <span>Обзор</span></button>
        <button :class="{ active: activeView === 'home' }" @click="activeView = 'home'">⌂ <span>Мой дом</span></button>
        <button :class="{ active: activeView === 'consultation' }" @click="activeView = 'consultation'">✦ <span>Энергосбережение</span></button>
        <button :class="{ active: activeView === 'history' }" @click="activeView = 'history'">◷ <span>История</span></button>
        <button :class="{ active: activeView === 'knowledge' }" @click="activeView = 'knowledge'">▤ <span>База знаний</span></button>
      </nav>
      <div class="sidebar-footer"><span class="online-dot" /> API подключён<br /><small>ruleset v{{ current?.rulesetVersion ?? 1 }}</small></div>
    </aside>

    <main class="main-content">
      <header class="topbar"><div><span class="eyebrow">Центр управления</span><h1>{{ activeView === 'knowledge' ? 'База знаний' : activeView === 'home' ? 'Мой дом' : activeView === 'history' ? 'История консультаций' : 'Энергия под контролем' }}</h1></div><div class="topbar-actions"><span class="avatar">АИ</span></div></header>
      <div v-if="error" class="alert error">{{ error }}</div><div v-if="notice" class="alert success">{{ notice }}</div>

      <section v-if="activeView === 'overview'" class="view-grid">
        <div class="hero-card"><span class="eyebrow">Умные решения для вашего дома</span><h2>Сократите расход энергии<br /><em>без потери комфорта.</em></h2><p>Экспертная система проанализирует устройства, найдёт подходящие меры и объяснит каждую рекомендацию.</p><button class="button" @click="activeView = 'consultation'">Запустить анализ <span>→</span></button></div>
        <div class="metric-card"><span class="eyebrow">Состояние системы</span><strong>{{ homes.length }}</strong><p>домов подключено</p><div class="metric-line"><span style="width: 78%" /></div><small>Данные актуальны</small></div>
        <div class="section-card recent"><div class="section-title"><h2>Последние консультации</h2><button class="text-button" @click="activeView = 'history'">Вся история →</button></div><div v-if="consultations.length" class="consultation-mini" v-for="item in consultations.slice(0, 3)" :key="item.consultationId"><span class="mini-icon">✦</span><div><strong>{{ modeLabels[item.mode] ?? item.mode }}</strong><small>{{ item.recommendations.length }} рекомендаций · версия {{ item.rulesetVersion }}</small></div><span class="mini-status">Готово</span></div><p v-else class="muted">Пока нет консультаций.</p></div>
      </section>

      <section v-else-if="activeView === 'home'" class="section-card page-card"><div class="section-title"><div><span class="eyebrow">Подключённые объекты</span><h2>Ваш дом</h2></div><button class="button secondary">+ Добавить устройство</button></div><div v-if="selectedHome" class="home-summary"><div class="home-icon">⌂</div><div><h3>{{ selectedHome.name }}</h3><p>{{ selectedHome.rooms.length }} помещений · {{ selectedHome.devices.length }} устройств</p></div></div><div v-else class="empty-state">Домов пока нет. Добавьте первый дом через API.</div></section>

      <section v-else-if="activeView === 'consultation'" class="consultation-layout"><div class="section-card consultation-form"><span class="eyebrow">Новая консультация</span><h2>Какой результат вам нужен?</h2><p class="muted">Выберите режим — экспертная система использует один и тот же набор фактов, меняя стратегию подбора плана.</p><div class="mode-selector"><button v-for="(label, key) in modeLabels" :key="key" :class="{ selected: mode === key }" @click="mode = key">{{ label }}<small>{{ key === 'analysis' ? 'Показать возможности' : key === 'balanced' ? 'Сохранить комфорт' : 'Достичь цели' }}</small></button></div><label class="field-label">Дом<select v-model="selectedHome"><option v-for="home in homes" :key="home.id" :value="home">{{ home.name }}</option></select></label><button class="button wide" :disabled="loading" @click="runConsultation">{{ loading ? 'Анализируем…' : 'Запустить консультацию →' }}</button></div><div class="section-card result-panel"><div class="section-title"><div><span class="eyebrow">Результат</span><h2>Рекомендации</h2></div><span v-if="current" class="status-pill">{{ current.status }}</span></div><div v-if="activeRecommendations.length" class="recommendations"><RecommendationCard v-for="item in activeRecommendations" :key="item.id" :recommendation="item" /></div><div v-else class="empty-state"><span class="empty-icon">✦</span><p>Запустите консультацию, чтобы получить персональный план энергосбережения.</p></div></div><div class="section-card trace-panel"><div class="section-title"><h2>Трасса вывода</h2><span class="eyebrow">Объяснимо и прозрачно</span></div><InferenceTrace :trace="current?.trace ?? []" /></div></section>

      <section v-else-if="activeView === 'history'" class="section-card page-card"><div class="section-title"><div><span class="eyebrow">Архив</span><h2>История консультаций</h2></div></div><div v-if="consultations.length" class="history-list"><div v-for="item in consultations" :key="item.consultationId" class="history-row"><span class="mini-icon">✦</span><div><strong>{{ modeLabels[item.mode] ?? item.mode }}</strong><small>{{ item.consultationId }} · ruleset v{{ item.rulesetVersion }}</small></div><span>{{ item.recommendations.length }} мер</span><button class="text-button" @click="current = item; activeView = 'consultation'">Открыть →</button></div></div><div v-else class="empty-state">История появится после первой консультации.</div></section>

      <section v-else class="section-card page-card"><div class="section-title"><div><span class="eyebrow">Версионируемые знания</span><h2>Правила эксперта</h2><p class="muted">{{ rules.length }} активных продукций · безопасный JSON DSL</p></div><button class="button" @click="publish">Опубликовать</button></div><RuleEditor :rules="rules" @publish="publish" @create="addRule" /></section>
    </main>
  </div>
</template>
