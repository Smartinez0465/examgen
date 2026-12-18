# Deploying ExamGen

## 1. Small Linux VPS (recommended)

The sandbox runs generated C through the host's Docker daemon, so the host needs Docker.

```bash
# install Docker, then:
git clone <your-repo> examgen && cd examgen
docker build -t examgen-sandbox backend/sandbox
docker build -t examgen .
# secrets live in a file, never on the command line or in git
printf 'ANTHROPIC_API_KEY=sk-...\n' > examgen.env && chmod 600 examgen.env
docker run -d --restart unless-stopped -p 127.0.0.1:8080:8080 \
  -v /var/run/docker.sock:/var/run/docker.sock -v examgen-data:/data \
  --env-file examgen.env examgen
```

Port 8080 is bound to localhost only: put a reverse proxy (Caddy, nginx) in front for TLS and
basic auth. Never commit `examgen.env` (add it to `.gitignore`).

Optional env (in the same env file): `LLM_PROVIDER`, `LLM_MODEL`. The image installs the `openai` extra, so
`LLM_PROVIDER=openai` (with `OPENAI_API_KEY`) works out of the box; for a local (non-Docker)
install run `pip install ".[openai]"` in `backend/` first.

**Warning: the app has no authentication.** Anyone who can reach the port can spend your LLM
key. Restrict access with a firewall / IP allowlist, or put a reverse proxy with basic auth in
front (e.g. Caddy `basicauth`) and publish the app only on localhost (`-p 127.0.0.1:8080:8080`).

## 2. Security note

Mounting the Docker socket gives the app container root-equivalent control of the host.
That is acceptable for a personal demo: the sandbox flags (`--network none`, 5 s, 256 MB,
read-only root) still contain the generated code. Don't run other services on that host.

## 3. Fly.io

`fly.toml` is provided (rename `examgen-CHANGEME`), but Fly Machines give you no host Docker
daemon, so the sandbox would need Docker running inside the machine (Docker-in-Docker /
a custom image). That is fiddly; use the VPS path instead.

```bash
fly launch --no-deploy --copy-config
fly volumes create examgen_data --size 1
fly secrets set ANTHROPIC_API_KEY=sk-... LLM_PROVIDER=anthropic
fly deploy
```
