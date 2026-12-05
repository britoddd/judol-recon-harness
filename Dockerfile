FROM python:3.11-slim
ARG NUCLEI_VERSION=3.3.7
RUN apt-get update && apt-get install -y --no-install-recommends \
        curl whois whatweb nmap unzip ca-certificates fonts-dejavu-core fonts-liberation libatomic1 \
    && curl -fsSL -o /tmp/n.zip https://github.com/projectdiscovery/nuclei/releases/download/v${NUCLEI_VERSION}/nuclei_${NUCLEI_VERSION}_linux_amd64.zip \
    && unzip /tmp/n.zip nuclei -d /usr/local/bin && rm /tmp/n.zip \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
RUN pip install --no-cache-dir -r requirements.txt && playwright install --with-deps chromium
RUN useradd -m -u 1000 recon && mkdir -p /work/output && chown recon /work/output
USER recon
# templates are fetched once at build time; runs use -disable-update-check
RUN nuclei -update-templates -silent || true
COPY harness ./harness
COPY tests ./tests
ENV OUTPUT_DIR=/work/output
ENTRYPOINT ["python", "-m", "harness"]
