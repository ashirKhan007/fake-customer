FROM mcr.microsoft.com/playwright/python:v1.66.0-noble
WORKDIR /app
COPY pyproject.toml ./
COPY fakecustomer ./fakecustomer
RUN pip install --no-cache-dir --break-system-packages .
USER pwuser
ENTRYPOINT ["fake-customer"]
