FROM node:22-alpine AS browser
WORKDIR /build
COPY web/package.json ./
RUN npm install
COPY web/rum-source.js ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY sdk ./sdk
COPY app ./app
RUN pip install --no-cache-dir ./sdk
COPY event_app.py ./
COPY web/index.html ./web/index.html
COPY --from=browser /build/rum.js ./web/rum.js
# SQLite needs a directory the non-root user can write; /app itself is root-owned.
RUN mkdir data && chown 65532:65532 data
ENV EVENT_DB_PATH=/app/data/events.db
USER 65532:65532
EXPOSE 8000
CMD ["python", "event_app.py"]
