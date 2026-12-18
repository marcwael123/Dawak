FROM python:3.12-slim
WORKDIR /srv
COPY mcp/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home mcpuser
COPY --chown=mcpuser:mcpuser --chmod=644 app/agent_contract.py mcp/server.py ./
USER mcpuser
EXPOSE 8000
CMD ["uvicorn", "server:application", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
