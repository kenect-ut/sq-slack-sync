FROM python:3.14-slim

WORKDIR /app

# Pull OS security updates for base packages (glibc, tar, systemd, etc.)
RUN apt-get update \
 && apt-get -y upgrade --no-install-recommends \
 && apt-get clean \
 && rm -rf /var/lib/apt/lists/*

# Copy requirements first for better caching
COPY requirements.txt .

# 1) Upgrade Python toolchain to patched versions
#    - pip >= 23.3 fixes CVE-2023-5752
#    - setuptools >= 78.1.1 fixes CVE-2025-47273; >=70.0.0 fixes CVE-2024-6345; >=65.5.1 fixes CVE-2022-40897
RUN python -m pip install --upgrade "pip>=23.3" "setuptools>=78.1.1"

# 2) Install your deps (won’t downgrade toolchain unless requirements force it)
RUN pip install --no-cache-dir -r requirements.txt

# 3) Remove old, bundled wheels that scanners flag (unused by your runtime)
#    These are shipped with CPython's ensurepip and often include old pip/setuptools versions.
RUN find /usr/local/lib -type d -path "*/python*/ensurepip/_bundled" -exec rm -rf {} + || true

# Copy application code
COPY . .

# Create a non-root user and set permissions
RUN useradd -m appuser && chown -R appuser:appuser /app
USER appuser

# Environment variables can be overridden at runtime
ENV SQUADCAST_TENANCY=squadcast.com
ENV LOG_LEVEL=INFO

# Command to run the application
CMD ["python", "main.py"]
