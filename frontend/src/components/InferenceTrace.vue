<script setup lang="ts">
defineProps<{ trace: Array<{ stepId: string; ruleId: string; conclusion: string; explanation: string }> }>()
</script>

<template>
  <div v-if="trace.length" class="trace-list">
    <div v-for="item in trace" :key="item.stepId" class="trace-item">
      <span class="trace-step">{{ item.stepId }}</span>
      <div><strong>{{ item.ruleId }} · {{ item.conclusion }}</strong><p>{{ item.explanation }}</p></div>
    </div>
  </div>
  <p v-else class="muted">Трасса появится после запуска консультации.</p>
</template>
