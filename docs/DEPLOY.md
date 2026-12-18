# Deploying ExamGen

## 1. Small Linux VPS (recommended)

The sandbox runs generated C through the host's Docker daemon, so the host needs Docker.

```bash
# install Docker, then:
git clone <your-repo> examgen && cd examgen
docker build -t examgen-sandbox backend/sandbox
docker build -t examgen .
docker run -d --restart unless-stopped -p 80:8080 \
  -v /var/run/docker.sock:/var/run/docker.sock -v examgen-data:/data \
  -e ANTHROPIC_API_KEY=sk-... examgen
```

Optional env: `LLM_PROVIDER`, `LLM_MODEL`.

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
