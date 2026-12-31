# Deploying ExamGen

## 1. Small Linux VPS (recommended)

The sandbox runs generated C through the host's Docker daemon, so the host needs Docker.

Logins use Supabase. From the dashboard (**Project Settings → API keys**) you need the project URL and
the **publishable** key (never a secret or service-role key). Both are public: the build compiles them into
the frontend, and the server needs them at runtime too. Building without the two `--build-arg` values still
succeeds, but login fails (the sign-up card shows "supabaseUrl is required.").

```bash
# install Docker, then:
git clone <your-repo> examgen && cd examgen
docker build -t examgen-sandbox backend/sandbox
SB_URL='https://<project-ref>.supabase.co'   # your project URL
SB_KEY='sb_publishable_...'                  # publishable key only
docker build -t examgen --build-arg VITE_SUPABASE_URL="$SB_URL" \
  --build-arg VITE_SUPABASE_PUBLISHABLE_KEY="$SB_KEY" .
# secrets live in a file (never in git); create it mode 600 first, then enter the key
# without echo so it stays out of shell history and `ps`
install -m 600 /dev/null examgen.env
read -rs -p 'Anthropic API key: ' K && printf 'ANTHROPIC_API_KEY=%s\n' "$K" > examgen.env && unset K
# SUPABASE_URL must be exactly the VITE_SUPABASE_URL built in above, or the CSP blocks every login
printf 'SUPABASE_URL=%s\nSUPABASE_PUBLISHABLE_KEY=%s\n' "$SB_URL" "$SB_KEY" >> examgen.env
docker run -d --restart unless-stopped -p 127.0.0.1:8080:8080 \
  -v /var/run/docker.sock:/var/run/docker.sock -v examgen-data:/data \
  --env-file examgen.env examgen
```

Never commit `examgen.env` (the root `.gitignore` already ignores it).

Optional env (in the same env file): `LLM_PROVIDER`, `LLM_MODEL`. The image installs the `openai` extra, so
`LLM_PROVIDER=openai` (with `OPENAI_API_KEY`) works out of the box; for a local (non-Docker)
install run `pip install ".[openai]"` in `backend/` first.

The command above binds port 8080 to localhost only; put a reverse proxy with TLS in front (e.g.
Caddy). Don't add HTTP basic auth at the proxy: it uses the same `Authorization` header as the app's
login token, so the API calls would fail.

Add HSTS at the HTTPS proxy, so browsers stick to HTTPS (the app doesn't send it itself). With Caddy:

```
exams.example.com {
    header Strict-Transport-Security "max-age=31536000"
    request_body {
        max_size 60MB
    }
    reverse_proxy 127.0.0.1:8080
}
```

`request_body` is there because the app reads a whole upload before it checks the token or its 25 MB
per-file limit; raise it if one upload of several files needs more.

In Supabase → **Authentication → Sign In / Providers → Email**, set the password rule. The sign-up form only
shows it; Supabase is what enforces it:

- **Confirm email**: on
- **Minimum password length**: 6
- **Password requirements**: "Lowercase, uppercase letters, digits and symbols"

Then, in Supabase → **Authentication → URL Configuration**, set the **Site URL** to the deployed
address (e.g. `https://exams.example.com`) and add it to **Redirect URLs**, so the sign-up confirmation
email links back to your app.

**Warning:** anyone who can reach the app can sign up and spend your LLM key. Each account is limited to
10 exams and 20 uploads per hour, but the number of accounts isn't capped, and the counts are kept in memory
(one server process; they reset on restart). Once your users have accounts, turn off new sign-ups in Supabase (Authentication settings), and/or
restrict access with a firewall / IP allowlist.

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
# create examgen.env as in section 1 (mode 600, key entered without echo, plus the two SUPABASE_ lines), then:
fly secrets import < examgen.env
fly secrets set LLM_PROVIDER=anthropic   # not a secret, fine on the command line
# the SUPABASE_URL in examgen.env and the VITE_SUPABASE_URL below must be exactly the same URL,
# or the CSP blocks every login
fly deploy --build-arg VITE_SUPABASE_URL='https://<project-ref>.supabase.co' \
  --build-arg VITE_SUPABASE_PUBLISHABLE_KEY='sb_publishable_...'
```

For HSTS on Fly, add this to `fly.toml` before deploying:

```toml
[http_service.http_options.response.headers]
  Strict-Transport-Security = "max-age=31536000"
```
