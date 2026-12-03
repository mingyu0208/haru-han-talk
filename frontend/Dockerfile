# 1) 빌드: 정적 파일(HTML·JS·CSS·글꼴) 생성
FROM node:22.23.5-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

# 2) 실행: nginx가 정적 파일과 /api 프록시를 함께 담당한다(설정은 infra/nginx 에서 마운트)
# 11단계: 1.27.5(alpine 3.21.3)는 Trivy 고위험 80건 → 1.30.8(alpine 3.24.4)
FROM nginx:1.30.8-alpine
RUN apk upgrade --no-cache
COPY --from=build /app/dist /usr/share/nginx/html
