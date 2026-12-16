FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --uid 10001 --create-home iasa && mkdir /data && chown iasa /data
COPY --chown=iasa:iasa . .
USER iasa
ENV IASA_DB=/data/iasa.sqlite3
EXPOSE 8000
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
