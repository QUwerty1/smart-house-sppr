<script setup lang="ts">
import { ref } from 'vue'

defineProps<{ rules: Array<Record<string, unknown>> }>()
const emit = defineEmits<{ publish: []; create: [rule: Record<string, unknown>] }>()
const id = ref('R99')
const description = ref('Новое правило из интерфейса')
const measure = ref('manual_measure')
const error = ref('')

function createRule() {
  error.value = ''
  if (!/^R\d{2,3}$/.test(id.value)) { error.value = 'ID должен иметь формат R99'; return }
  emit('create', {
    id: id.value, revision: 1, category: 'strategy', priority: 10,
    description: description.value,
    conditions: { leaf: { fact_type: 'DeviceContext', field: 'device.mode', operator: 'eq', value: 'normal' } },
    conclusions: [{ type: 'propose_measure', measure: measure.value }],
  })
}
</script>

<template>
  <div class="rule-table">
    <div class="rule-row rule-head"><span>ID</span><span>Описание</span><span>Категория</span><span>Статус</span></div>
    <div v-for="rule in rules" :key="String(rule.id)" class="rule-row">
      <strong>{{ rule.id }}</strong><span>{{ rule.description }}</span><span>{{ rule.category }}</span><span class="status-pill">{{ rule.status }}</span>
    </div>
  </div>
  <div class="rule-create">
    <span class="eyebrow">Новое правило через DSL</span>
    <div class="rule-form-row"><input v-model="id" aria-label="ID правила" placeholder="R99" /><input v-model="description" aria-label="Описание правила" placeholder="Описание" /><input v-model="measure" aria-label="Код меры" placeholder="manual_measure" /><button class="button secondary" @click="createRule">Добавить правило</button></div>
    <small v-if="error" class="form-error">{{ error }}</small>
  </div>
  <button class="button secondary" @click="emit('publish')">Опубликовать текущий набор</button>
</template>
