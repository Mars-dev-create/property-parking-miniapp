<script setup lang="ts">
import StatisticsModulePage from "@/components/statistics/StatisticsModulePage.vue";
</script>

<template><StatisticsModulePage module="building_utilities" /></template>

<style scoped lang="scss">
/* 页面无自身样式，占位规则用于让构建产出 index.wxss，保证微信开发者工具四件套齐全 */
.statistics-module-page-host { min-width: 0; }
</style>
