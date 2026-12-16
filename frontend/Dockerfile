# 第一阶段：构建前端静态文件
FROM node:20-alpine AS build
# 默认国内 npm 源（官方源：https://registry.npmjs.org）
ARG NPM_REGISTRY=https://registry.npmmirror.com
WORKDIR /app
COPY package*.json ./
RUN npm install --registry "$NPM_REGISTRY"
COPY . .
RUN npm run build

# 第二阶段：Nginx 托管静态文件并转发 /api、/ws
FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
