# Web image: the built 3D frontend, served by nginx, with the API proxied to the
# agent container.
#
# Multi-stage so node and the source tree never reach the runtime image. The
# result holds static files and an nginx config, which is why this container can
# be exposed publicly while the agent container stays on the internal network
# with the API keys.
FROM node:22-bookworm AS build

WORKDIR /src
COPY dashboard/frontend/package.json dashboard/frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY dashboard/frontend/ ./
RUN npm run build

FROM nginx:1.27-alpine

COPY docker/web/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /src/dist /usr/share/nginx/html

EXPOSE 80
