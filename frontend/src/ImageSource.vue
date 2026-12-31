<script setup lang="ts">
// Phones: the two ways to provide an image. iOS draws its own file menu next to the finger,
// so these buttons stay in the middle of the screen; the camera opens without any menu.
defineProps<{ camera: string; library: string }>()
defineEmits<{ pick: [source: 'camera' | 'library'] }>()
</script>

<template>
  <div class="image-source">
    <button class="btn primary" @click="$emit('pick', 'library')">{{ library }}</button>
    <button class="btn" @click="$emit('pick', 'camera')">{{ camera }}</button>
  </div>
</template>
