FROM python:3.14-slim
WORKDIR /app
COPY requirements-lock.txt .
RUN pip install --no-cache-dir -r requirements-lock.txt
COPY . .
RUN useradd --create-home tutor && mkdir -p /app/runtime && chown -R tutor:tutor /app
USER tutor
ENV TUTOR_MODE=gemini TUTOR_DATA_DIR=/app/runtime CODEFORGE_REQUIRE_AUTH=true
EXPOSE 8501
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:' + __import__('os').getenv('PORT','8501') + '/_stcore/health',timeout=5)"
CMD ["python", "scripts/start.py"]
