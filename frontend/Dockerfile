FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

FROM nginx:1.27-alpine
# The image renders templates/*.template into conf.d at start; the filter keeps nginx's own $variables intact.
ENV NGINX_ENVSUBST_FILTER=^BIZLOOP_ \
    BIZLOOP_BEHIND_PROXY=0
COPY nginx.conf /etc/nginx/templates/default.conf.template
COPY nginx/ /etc/nginx/snippets/
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
