# Tests : docker build --target test -t ihm-test ihm && docker run --rm ihm-test
FROM node:24-alpine AS test
WORKDIR /ihm
COPY package.json ./
COPY public ./public
COPY tests ./tests
CMD ["node", "--test"]

# Image finale (étape par défaut) : nginx, les fichiers statiques et le proxy.
FROM nginx:alpine AS runtime
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY public /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=10s --timeout=3s --retries=3 \
    CMD ["wget", "-q", "--spider", "http://127.0.0.1/"]
