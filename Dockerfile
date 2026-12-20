# One image for both Python services. Set APP_ENTRY=fetch_agent.py for the agent.
FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir "uagents==0.26.1" "luxor-ai==1.12.3"
COPY *.py ./
ENV PYTHONUNBUFFERED=1
CMD ["sh", "-c", "exec python ${APP_ENTRY:-server.py}"]
