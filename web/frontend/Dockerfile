# Next.js standalone build. Build context: web/frontend.
# WORKDIR is /src, not /app: with /app the route file becomes /app/app/app/layout.tsx
# and prerendering /app loses the AuthProvider context ("useAuth must be used inside
# <AuthProvider>"). The same build passes on a host path without that collision.
FROM node:20-alpine AS deps
WORKDIR /src
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

FROM node:20-alpine AS build
WORKDIR /src
ENV NEXT_TELEMETRY_DISABLED=1
COPY --from=deps /src/node_modules ./node_modules
COPY . .
# BACKEND_URL is read by the /api rewrite at build time and baked into the routes manifest.
ARG BACKEND_URL=http://backend:8000
ENV BACKEND_URL=$BACKEND_URL
RUN npm run build

FROM node:20-alpine
WORKDIR /src
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
COPY --from=build /src/.next/standalone ./
COPY --from=build /src/.next/static ./.next/static
COPY --from=build /src/public ./public
EXPOSE 3000
CMD ["node", "server.js"]
