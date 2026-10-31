# Frontend image: build the site once, then serve the files with nginx.
# Build and start it from the repo root:   docker compose up -d --build frontend

# --- stage 1: compile the React app into plain files
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# These are baked into the files at build time. The backend address is the one the
# BROWSER uses (the host's published port), not the Compose-internal name.
ARG VITE_BACKEND_BASE_URL=http://localhost:8000
ENV VITE_API_MODE=http
ENV VITE_BACKEND_BASE_URL=$VITE_BACKEND_BASE_URL
RUN npm run build

# --- stage 2: serve them
FROM nginx:alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
