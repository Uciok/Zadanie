FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir "fastmcp==4.2.6" tzdata
COPY server.py .
RUN mkdir /data
CMD ["python", "server.py"]
