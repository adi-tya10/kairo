FROM node:20-alpine AS base

WORKDIR /app
RUN corepack enable pnpm

COPY apps/web/package.json apps/web/pnpm-lock.yaml* apps/web/pnpm-workspace.yaml* ./
RUN pnpm install --frozen-lockfile

COPY apps/web/ ./
RUN pnpm build

EXPOSE 3000
ENV PORT=3000

CMD ["pnpm", "start"]
