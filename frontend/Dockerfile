FROM node:22-slim AS build
WORKDIR /srv
ENV DOCKER=1 NEXT_TELEMETRY_DISABLED=1
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
ARG NEXT_PUBLIC_CONTACT_EMAIL SS_PLATFORM_DOMAIN
ENV NEXT_PUBLIC_CONTACT_EMAIL=$NEXT_PUBLIC_CONTACT_EMAIL SS_PLATFORM_DOMAIN=$SS_PLATFORM_DOMAIN
RUN npm run build && mkdir -p public

FROM node:22-slim
WORKDIR /srv
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
COPY --from=build --chown=node:node /srv/.next/standalone ./
COPY --from=build --chown=node:node /srv/.next/static ./.next/static
COPY --from=build --chown=node:node /srv/public ./public
USER node
CMD ["node", "server.js"]
