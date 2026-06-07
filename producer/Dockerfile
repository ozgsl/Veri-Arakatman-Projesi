FROM python:3.11-slim
WORKDIR /app
COPY producer.py .
ENV BATCH_SIZE=1
ENV DELAY_MS=50
CMD ["python", "-u", "producer.py"]
