FROM python:3.11-slim
WORKDIR /app

# Copy all middleware modules
COPY middleware.py .
COPY patterns/ ./patterns/
COPY filters/  ./filters/
COPY enrichers/ ./enrichers/
COPY formatters/ ./formatters/

# Output directory (mounted as volume)
RUN mkdir -p /output

EXPOSE 9000 8080
CMD ["python", "-u", "middleware.py"]
