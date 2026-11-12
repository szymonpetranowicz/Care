FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json* ./
RUN if [ -f package-lock.json ]; then npm ci; else npm install; fi
COPY . .
RUN npm run build

FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY auth.sh /docker-entrypoint.d/40-care-auth.sh
RUN sed -i 's/\r$//' /docker-entrypoint.d/40-care-auth.sh \
    && chmod +x /docker-entrypoint.d/40-care-auth.sh \
    && touch /etc/nginx/care-auth.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
