# Deploying ExamGen

## 1. Small Linux VPS (recommended)

The sandbox runs generated C through the host's Docker daemon, so the host needs Docker.

```bash
# install Docker, then:
git clone <your-repo> examgen && cd examgen
docker build -t examgen-sandbox backend/sandbox
docker build -t examgen .
# secrets live in a file (never in git); create it mode 600 first, then enter the key
# without echo so it stays out of shell history and `ps`
install -m 600 /dev/null examgen.env
read -rs -p 'Anthropic API key: ' K && printf 'ANTHROPIC_API_KEY=%s\n' "$K" > examgen.env && unset K
docker run -d --restart unless-stopped -p 127.0.0.1:8080:8080 \
  -v /var/run/docker.sock:/var/run/docker.sock -v examgen-data:/data \
  --env-file examgen.env examgen
```

Never commit `examgen.env` (the root `.gitignore` already ignores it).

Optional env (in the same env file): `LLM_PROVIDER`, `LLM_MODEL`. The image installs the `openai` extra, so
`LLM_PROVIDER=openai` (with `OPENAI_API_KEY`) works out of the box; for a local (non-Docker)
install run `pip install ".[openai]"` in `backend/` first.

**Warning: the app has no authentication.** Anyone who can reach the port can spend your LLM
key. The command above binds port 8080 to localhost only; put a reverse proxy with TLS and basic
auth in front (e.g. Caddy `basicauth`), and/or restrict access with a firewall / IP allowlist.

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
# create examgen.env exactly as in section 1 (mode 600, key entered without echo), then:
fly secrets import < examgen.env
fly secrets set LLM_PROVIDER=anthropic   # not a secret, fine on the command line
fly deploy
```
