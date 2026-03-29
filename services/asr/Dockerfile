FROM nvcr.io/nvidia/nemo:24.05

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY server.py .

EXPOSE 9000

HEALTHCHECK --interval=10s --timeout=5s --retries=3 \
  CMD python3 -c "import websockets, asyncio; asyncio.run(websockets.connect('ws://localhost:9000/v1/realtime'))" || exit 1

CMD ["python", "server.py"]
