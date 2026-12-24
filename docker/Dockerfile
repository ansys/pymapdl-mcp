FROM python:3.12-slim AS build

WORKDIR /src
COPY . .
RUN pip install --no-cache-dir --prefix=/install .

FROM python:3.12-slim

# Add labels for metadata
LABEL org.opencontainers.image.title="PyMAPDL MCP Server"
LABEL org.opencontainers.image.description="Model Context Protocol server for Ansys MAPDL through PyMAPDL"
LABEL org.opencontainers.image.source="https://github.com/ansys/pymapdl-mcp"
LABEL org.opencontainers.image.licenses="Apache-2.0"
LABEL org.opencontainers.image.authors="German Martinez-Ayuso,Camille Latapie,pyansys.core@ansys.com"
LABEL org.opencontainers.image.vendor="ANSYS, Inc."

# Legacy Contact Labels (for backward compatibility)
LABEL description="Model Context Protocol server for Ansys MAPDL through PyMAPDL"
LABEL email="pyansys.core@ansys.com"

COPY --from=build /install /usr/local

# Create non-root user
RUN groupadd -g 1000 ansys && \
    useradd -m -d /home/ansys -s /bin/bash -g ansys -u 1000 ansys && \
    mkdir -p /workspace && \
    chown ansys:ansys /workspace

ENV PYTHONUNBUFFERED=1

# Set default environment variables
ENV PYMAPDL_START_INSTANCE=false
ENV PYMAPDL_IP=host.docker.internal
ENV PYMAPDL_PORT=50052

ENV HTTP_HOST=0.0.0.0
ENV HTTP_PORT=8080

# Expose the ports
EXPOSE ${HTTP_PORT}
EXPOSE ${PYMAPDL_PORT}

# Create entrypoint
RUN echo '#!/bin/bash\n\
set -e\n\
\n\
echo "Starting PyMAPDL MCP Server with HTTP transport..."\n\
echo "MAPDL connection: $PYMAPDL_IP:$PYMAPDL_PORT"\n\
echo "HTTP server: $HTTP_HOST:$HTTP_PORT"\n\
\n\
# Start the MCP server with HTTP transport\n\
exec ansys-mapdl-mcp \\\n\
    --connect-on-startup \\\n\
    --transport http \\\n\
    --ip "$PYMAPDL_IP" \\\n\
    --port "$PYMAPDL_PORT" \\\n\
    --http-host "$HTTP_HOST" \\\n\
    --http-port "$HTTP_PORT"\n\
' > /entrypoint.sh && chmod +x /entrypoint.sh

USER ansys
WORKDIR /workspace

ENTRYPOINT ["/entrypoint.sh"]
