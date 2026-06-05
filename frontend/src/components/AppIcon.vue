<script setup lang="ts">
/**
 * 原创线性矢量图标集。全部手绘 path，统一 24×24 视框、圆角线帽、
 * 描边继承 currentColor（随墨绿主题色走），不依赖任何第三方图标库。
 */
import { computed } from 'vue'

const props = defineProps<{
  name:
    | 'logo'
    | 'chat'
    | 'docs'
    | 'search'
    | 'summarize'
    | 'writing'
    | 'graph'
  size?: number | string
}>()

const sizeStyle = computed(() => {
  if (props.size == null) {
    return undefined
  }
  const v = typeof props.size === 'number' ? `${props.size}px` : props.size
  return { width: v, height: v }
})
</script>

<template>
  <svg
    class="app-icon"
    :style="sizeStyle"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    stroke-width="1.6"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
    focusable="false"
  >
    <!-- 品牌：一本翻开的书（知识库意象） -->
    <template v-if="name === 'logo'">
      <path d="M12 6.4C9.6 4.9 5.8 4.9 3.8 5.9V18.3c2-1 5.8-1 8.2.6" />
      <path d="M12 6.4c2.4-1.5 6.2-1.5 8.2-.5V18.3c-2-1-5.8-1-8.2.6" />
      <path d="M12 6.4V19.5" />
    </template>

    <!-- 对话：气泡 + 两条文字线 -->
    <template v-else-if="name === 'chat'">
      <path
        d="M20 6.2A2.2 2.2 0 0 0 17.8 4H6.2A2.2 2.2 0 0 0 4 6.2V14a2.2 2.2 0 0 0 2.2 2.2H8v3.4L11.8 16.2h6A2.2 2.2 0 0 0 20 14Z"
      />
      <path d="M8 8.8h8" />
      <path d="M8 11.8h5" />
    </template>

    <!-- 文档：带折角的文件 + 文本线 -->
    <template v-else-if="name === 'docs'">
      <path
        d="M13.6 3H7A1.6 1.6 0 0 0 5.4 4.6v14.8A1.6 1.6 0 0 0 7 21h10a1.6 1.6 0 0 0 1.6-1.6V8Z"
      />
      <path d="M13.6 3v5h5" />
      <path d="M9 12.5h6" />
      <path d="M9 16h4" />
    </template>

    <!-- 搜索：放大镜 -->
    <template v-else-if="name === 'search'">
      <circle cx="11" cy="11" r="6.2" />
      <path d="M20 20l-4.4-4.4" />
    </template>

    <!-- 总结：逐行递减的摘要线（提炼归纳） -->
    <template v-else-if="name === 'summarize'">
      <path d="M4.5 6h15" />
      <path d="M4.5 10.5h15" />
      <path d="M4.5 15h10" />
      <path d="M4.5 19.5h6.5" />
    </template>

    <!-- 写作：钢笔 -->
    <template v-else-if="name === 'writing'">
      <path
        d="M4 20l.9-3.9L15.6 5.4a2 2 0 0 1 2.9 0l.1.1a2 2 0 0 1 0 2.9L7.9 19.1Z"
      />
      <path d="M13.8 7.2l3 3" />
      <path d="M4 20l3.9-.9" />
    </template>

    <!-- 知识图谱：三节点连线 -->
    <template v-else-if="name === 'graph'">
      <path d="M7.6 16.4 11.4 9" />
      <path d="M12.6 9 16.6 14.6" />
      <path d="M8.4 17.2 16 15.4" />
      <circle cx="7" cy="17" r="2.1" fill="currentColor" stroke="none" />
      <circle cx="12" cy="8" r="2.1" fill="currentColor" stroke="none" />
      <circle cx="17" cy="15" r="2.1" fill="currentColor" stroke="none" />
    </template>
  </svg>
</template>

<style scoped>
.app-icon {
  display: inline-block;
  width: 1em;
  height: 1em;
  flex-shrink: 0;
  vertical-align: -0.16em;
}
</style>
