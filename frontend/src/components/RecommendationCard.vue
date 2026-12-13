<script setup lang="ts">
import type { Recommendation } from '../services/api'
defineProps<{ recommendation: Recommendation }>()
</script>

<template>
  <article class="recommendation-card">
    <div class="recommendation-icon">↗</div>
    <div class="recommendation-content">
      <span class="eyebrow">{{ recommendation.ruleIds.join(', ') || 'Экспертная мера' }}</span>
      <h3>{{ recommendation.measureCode.replace(/_/g, ' ') }}</h3>
      <p>{{ recommendation.explanation }}</p>
      <small v-if="recommendation.savingKwh === null">Экономия пока неизвестна — нужны измерения</small>
      <small v-else>Экономия: {{ recommendation.savingKwh }} кВт·ч</small>
    </div>
  </article>
</template>
