# =============================================================================
# AubeSonore Backend — built by CI (site.yml, job publish), pulled by the server
# =============================================================================

# -----------------------------------------------------------------------------
# Stage 1: install all workspace deps
# -----------------------------------------------------------------------------
FROM node:22.23.5-slim@sha256:be979e5523c76fa4d5ca4ebd3099078f220aa47ec39c48ad5b5df9314debd6eb AS deps
RUN corepack enable pnpm

WORKDIR /app

COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
COPY apps/backend/package.json ./apps/backend/
COPY packages/shared-types/package.json ./packages/shared-types/

RUN pnpm install --frozen-lockfile

# -----------------------------------------------------------------------------
# Stage 2: build shared packages
# -----------------------------------------------------------------------------
FROM deps AS builder

COPY packages/shared-types ./packages/shared-types
COPY apps/backend ./apps/backend
COPY tsconfig.base.json ./

RUN pnpm --filter @aubesonore/shared-types build

# -----------------------------------------------------------------------------
# Stage 3: minimal runtime
# -----------------------------------------------------------------------------
FROM oven/bun:1.4.4-slim@sha256:1846adf22496bd711036aae8be147e57bdebbaea2e5264e3e0b5af1db187d9a4 AS runner

RUN groupadd --system --gid 1001 bunjs && \
    useradd --system --uid 1001 --gid bunjs bunjs

WORKDIR /app

ENV NODE_ENV=production

COPY --from=builder /app/package.json ./
COPY --from=builder /app/pnpm-workspace.yaml ./
COPY --from=builder /app/node_modules ./node_modules
COPY --from=builder /app/packages ./packages
COPY --from=builder /app/apps/backend ./apps/backend

RUN chown -R bunjs:bunjs /app
# The cover store's mount point (compose.yaml, cover_store), the backend's to write.
RUN mkdir -p /srv/cover-store && chown bunjs:bunjs /srv/cover-store

USER bunjs

WORKDIR /app/apps/backend

EXPOSE 3000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD bun -e "fetch('http://127.0.0.1:3000/health').then(r => process.exit(r.ok ? 0 : 1)).catch(() => process.exit(1))"

# The commit CI builds from (site.yml, IMAGE_BUILD_ARGS), which /health reports; empty elsewhere,
# where the backend says `local`. Last, so a new commit invalidates no layer above.
ARG GIT_SHA=""
ENV GIT_SHA=$GIT_SHA

CMD ["bun", "run", "src/index.ts"]
