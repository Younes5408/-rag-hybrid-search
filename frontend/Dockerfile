# syntax=docker/dockerfile:1

# ---- build the Angular app ----
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# plain `ng build` produces a production build: angular.json's build target sets
# defaultConfiguration to "production"
RUN node node_modules/@angular/cli/bin/ng.js build

# ---- serve static files via nginx + reverse proxy ----
FROM nginx:alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist/frontend/browser /usr/share/nginx/html
EXPOSE 80
