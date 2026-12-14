# syntax=docker/dockerfile:1

# Vite emits portable static files. Keep Node and npm on the native build host.
FROM --platform=$BUILDPLATFORM node:22-alpine AS builder

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

# Fingerprint source files without exporting another copy of the artwork to GHA.
# A proxy-only edit should not invalidate the Vite build.
COPY --exclude=src --exclude=nginx --exclude=Dockerfile . .
RUN --mount=type=bind,source=src,target=/app/src npm run build

FROM nginx:alpine AS runtime

COPY nginx/default.conf /etc/nginx/conf.d/default.conf
COPY --link --from=builder /app/dist /usr/share/nginx/html

EXPOSE 80 443

CMD ["nginx", "-g", "daemon off;"]
