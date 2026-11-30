FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends git less && rm -rf /var/lib/apt/lists/*
WORKDIR /app
RUN git clone https://github.com/pallets/click.git /app && git checkout {base_commit} && git log -1 --format=%H
RUN pip install --no-cache-dir -e . pytest==8.4.1
