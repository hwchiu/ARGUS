FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -u 10001 -m argus && mkdir /data && chown argus /data
COPY *.py index.html ./
COPY domains ./domains
ENV ARGUS_DB=/data/argus.db
USER argus
CMD ["python","agent.py"]
