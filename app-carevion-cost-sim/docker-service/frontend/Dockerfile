FROM public.ecr.aws/docker/library/python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        curl \
        wget \
    && apt-get clean && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
RUN find . -type d -name "__pycache__" -exec rm -rf {} + \
    && find . -type f -name "*.pyc" -exec rm -f {} +

EXPOSE 8805

CMD ["streamlit", "run", "app.py", \
     "--server.port=8805", \
     "--server.address=0.0.0.0", \
     "--server.headless=true"]
