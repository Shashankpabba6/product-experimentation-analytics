FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 MPLCONFIGDIR=/tmp/mpl
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY analysis ./analysis
COPY sql ./sql
COPY tests ./tests
COPY dashboard/index.html ./dashboard/index.html
RUN useradd --create-home app && mkdir -p data reports/figures && chown -R app /app
USER app
CMD ["python", "-m", "analysis.report"]
