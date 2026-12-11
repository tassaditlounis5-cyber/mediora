FROM python:3.12-slim
WORKDIR /app
COPY server.py ./
COPY public ./public
RUN useradd --create-home mediora && mkdir -p /app/data && chown -R mediora:mediora /app/data
USER mediora
ENV MEDIORA_HOST=0.0.0.0 MEDIORA_PORT=8000
EXPOSE 8000
VOLUME ["/app/data"]
CMD ["python","server.py"]
