FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY server.py engine.py backup.py ./
COPY public ./public
EXPOSE 8080
VOLUME ["/app/data"]
CMD ["python","server.py"]
