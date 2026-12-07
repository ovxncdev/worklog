# syntax=docker/dockerfile:1

# ---------------------------------------------------------------------------
# build: compile the React application into static files.
# ---------------------------------------------------------------------------
FROM node:22-alpine AS build

WORKDIR /app

# Dependencies first, so this layer is reused until the lockfile changes.
# npm ci installs exactly what package-lock.json pins.
COPY package.json package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci

COPY . .
RUN npm run build

# ---------------------------------------------------------------------------
# runtime: Nginx serving the static files and proxying /api to the backend.
# The unprivileged image runs as a non-root user and listens on 8080.
# ---------------------------------------------------------------------------
FROM nginxinc/nginx-unprivileged:stable-alpine AS runtime

COPY nginx/default.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 8080

HEALTHCHECK --interval=10s --timeout=3s --start-period=5s --retries=5 \
    CMD ["wget", "--quiet", "--spider", "http://127.0.0.1:8080/nginx-health"]
