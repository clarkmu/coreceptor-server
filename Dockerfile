FROM python:3.11-slim

LABEL maintainer="Michael Clark <clarkmu@unc.edu>"
LABEL description="FastAPI server to process Coreceptor submissions"

RUN useradd -u 1001 -m appuser

WORKDIR /app

# Install system dependencies needed for Playwright
RUN apt-get update && apt-get install -y \
    curl wget unzip gnupg \
    fonts-liberation \
    libnss3 libatk-bridge2.0-0 libxss1 libasound2 libgtk-3-0 \
    libxshmfence1 libgbm1 libxrandr2 libxdamage1 libdrm2 \
    libxcomposite1 libxfixes3 libxext6 libx11-xcb1 \
 && apt-get clean && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Install Playwright browsers into shared, root-owned folder
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
RUN mkdir -p /ms-playwright && \
    python -m playwright install

# Set env vars so the runtime user finds the browsers
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
ENV PLAYWRIGHT_SKIP_VALIDATE_HOST_REQUIREMENTS=true

COPY --chown=1001:0 ./app /app

# Ensure app dir is writable
RUN chown -R 1001:0 /app && chmod -R g+rw /app && \
    chmod -R a+rx /ms-playwright

EXPOSE 8080

USER 1001

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080"]