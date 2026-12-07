# MedSignal evidence explorer: Next.js static UI + Rust API in one image (ADR-0028).
#
# Build the data bundle first (needs the pipeline outputs, which are not in git):
#   uv run python -m medsignal.app.export --config configs/app.yaml
# Then:
#   docker build -t medsignal-explorer .
#   docker run --rm -p 7860:7860 medsignal-explorer      # http://localhost:7860
#
# Port 7860 is what Hugging Face Docker Spaces expect.

FROM node:24-bookworm-slim AS web
WORKDIR /web
ENV NEXT_TELEMETRY_DISABLED=1
COPY explorer/web/package.json explorer/web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY explorer/web/ ./
RUN npm run build

FROM rust:1-slim-bookworm AS server
WORKDIR /server
COPY explorer/server/Cargo.toml explorer/server/Cargo.lock ./
COPY explorer/server/src ./src
RUN cargo build --release --locked

FROM debian:bookworm-slim
RUN useradd --create-home --uid 1000 app
WORKDIR /app
COPY --from=server /server/target/release/medsignal-explorer /usr/local/bin/medsignal-explorer
COPY --from=web /web/out ./web
COPY data/processed/app ./data
ENV MEDSIGNAL_DATA=/app/data MEDSIGNAL_WEB=/app/web PORT=7860
USER app
EXPOSE 7860
CMD ["medsignal-explorer"]
