FROM ghcr.io/astral-sh/uv:0.7.14@sha256:cda0fdc9b6066975ba4c791597870d18bc3a441dfc18ab24c5e888c16e15780c AS uv
FROM python:3.12.4-slim-bookworm@sha256:a3e58f9399353be051735f09be0316bfdeab571a5c6a24fd78b92df85bcb2d85

COPY --from=uv /uv /uvx /usr/local/bin/
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /opt/actaint-env
COPY environment/pyproject.toml environment/uv.lock ./
RUN uv sync --frozen --no-dev --no-cache
ENV PATH="/opt/actaint-env/.venv/bin:${PATH}"

COPY third_party/ACTaint/src /opt/ACTaint/src
COPY tools/check_environment.py /opt/experiment/tools/check_environment.py
WORKDIR /opt/ACTaint
ENTRYPOINT ["uv", "run", "--project", "/opt/actaint-env", "--frozen", "--offline", "python"]
CMD ["/opt/experiment/tools/check_environment.py"]
