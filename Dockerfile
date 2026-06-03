# Container image for the Canadian Ammo Price Compare app.
#
#   docker build -t ammo-compare .
#   docker run -p 8000:8000 ammo-compare
#
# On a hosting platform that injects $PORT (Render, Railway, Fly.io, etc.) the
# app binds 0.0.0.0:$PORT automatically -- see run.py.
FROM python:3.11-slim

WORKDIR /app

# Install deps first so they're cached across code changes.
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Default port for local `docker run`; platforms override with $PORT.
ENV PORT=8000
EXPOSE 8000

# --no-install: deps are already baked into the image, so skip the venv
# bootstrap and just start the server.
CMD ["python", "run.py", "--no-install"]
