<template>
  <router-view />
</template>

<style>
html, body, #app { margin: 0; height: 100%; }
/* 平台只做了浅色界面：显式声明浅色方案和背景，避免浏览器/系统处于深色模式时页面底色变黑、文字看不清 */
html { color-scheme: light; }
body { background: #f5f7fa; color: #191919; }
</style>
