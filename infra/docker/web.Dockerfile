# Build context: repository root (pnpm workspace).
FROM node:26-alpine
# Node 25+ no longer bundles corepack, so install the pinned pnpm from npm (musl binary is published).
RUN npm install -g pnpm@12.31.0
WORKDIR /app
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
COPY apps/web/package.json apps/web/package.json
COPY packages/shared/package.json packages/shared/package.json
RUN pnpm install --frozen-lockfile --filter skillradar-web...
COPY apps/web apps/web
COPY packages/shared packages/shared
CMD ["pnpm", "--filter", "skillradar-web", "dev"]
