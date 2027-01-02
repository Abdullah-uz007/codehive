# The image generated projects run in. Build it with:
#   docker build -t codehive-sandbox sandbox
FROM python:3.12-slim

COPY requirements.txt /harness/requirements.txt
RUN pip install --no-cache-dir -r /harness/requirements.txt

COPY harness.py /harness/harness.py

RUN useradd --uid 1000 --no-create-home runner
USER 1000:1000
ENV HOME=/tmp MPLBACKEND=Agg MPLCONFIGDIR=/tmp/mpl PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONIOENCODING=utf-8
WORKDIR /work

ENTRYPOINT ["python", "-I", "/harness/harness.py"]
