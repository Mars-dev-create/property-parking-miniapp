<script setup lang="ts">
defineProps<{
  submitting: boolean;
  disabled: boolean;
}>();

defineEmits<{
  submit: [code: string];
}>();
</script>

<template>
  <view v-if="false" />
</template>
