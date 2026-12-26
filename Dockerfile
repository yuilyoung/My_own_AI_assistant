FROM node:22-bookworm-slim AS web
WORKDIR /build/apps/web
COPY apps/web/package*.json ./
# Optional corporate CA bundle stays in the BuildKit mount, never in the image.
RUN --mount=type=secret,id=build_ca \
    if [ -s /run/secrets/build_ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/build_ca; fi && \
    npm ci --no-audit --no-fund
COPY apps/web/ ./
COPY apps/diagnostics/ /build/apps/diagnostics/
RUN npm run build && chmod -R a+rX dist

FROM python:3.12-slim-bookworm
WORKDIR /app
COPY pyproject.toml requirements.txt ./
COPY services/ services/
RUN --mount=type=secret,id=build_ca \
    if [ -s /run/secrets/build_ca ]; then export PIP_CERT=/run/secrets/build_ca; fi && \
    pip install --no-cache-dir -r requirements.txt . && useradd --create-home assistant \
    && mkdir /app/.local-data && chown assistant:assistant /app/.local-data
COPY --from=web /build/apps/web/dist apps/web/dist
USER assistant
ENV ASSISTANT_HOST=0.0.0.0
EXPOSE 10000
CMD ["my-assistant"]
