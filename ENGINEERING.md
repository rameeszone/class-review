# Engineering guide: how we build and ship class-review

Read this with [PLAN.md](PLAN.md). PLAN.md says **what** to build; this file says **how** we build, run and deploy it.

## Names and places

| Thing | Value |
|---|---|
| Project / image / resource prefix | `class-review` |
| GitHub repo | `rameeszone/class-review` (public; no data, no secrets) |
| Public URL | `https://class-review.rameesmuhammed.com` |
| AWS CLI profile | `class-review` |
| AWS region | `ap-south-1` (Mumbai), Route 53 is global |
| Branch | `main` (protected: PRs with green CI; owner merges) |

AWS account IDs and role ARNs are **never** written in code, docs or logs. Workflows read the role ARN
from the GitHub repository **secret** `AWS_ROLE_ARN` (secrets are masked in the public Actions logs;
variables are not) and the region from the repository variable `AWS_REGION`.

## Principles

- Clean architecture and SOLID, applied **pragmatically**: clear modules, small single-purpose functions,
  no ceremony for simple parts.
- Configuration is read in one place (`config.py`). Nothing else reads environment variables.
- Never commit secrets. Locally they live in a git-ignored `.env`; in AWS, in SSM Parameter Store.
- Add tests with features (pytest). Lint with ruff.
- **Build once, deploy the same image.** Images are tagged with the commit SHA.
- **No click-ops.** Everything in AWS is created by OpenTofu so it can be destroyed in one command.
- **No SSH.** The server is reached through SSM Session Manager.

## Stack

- **App:** Python 3.12, Streamlit (simple, accessible UI).
- **Media:** FFmpeg (audio + frames), OpenCV (faces, brightness, blur, background similarity),
  librosa/numpy (energy, silence, pace), faster-whisper (local transcription when no `.vtt` is given).
- **LLM:** one small provider-agnostic wrapper; the API key comes from config. Only anonymised text is sent.
- **Container:** Docker (python:3.12-slim + ffmpeg), runs as a non-root user.
- **Edge:** Caddy as reverse proxy with automatic HTTPS (Let's Encrypt).
- **Infra:** OpenTofu ≥ 1.10, AWS provider.
- **CI/CD:** GitHub Actions with OIDC to AWS (no stored AWS keys).

## Repository layout

The code architecture (layers, ports, folder structure) is locked in [ARCHITECTURE.md](ARCHITECTURE.md)
(decision D8). Top level:

- `app/`: Python package, in four layers (dependencies point inward only)
  - `domain/`: pure rules (models, rubric, teacher, anonymise, language, criteria, rating)
  - `application/`: use cases + `ports.py` (Protocol interfaces)
  - `adapters/`: FFmpeg, transcript (VTT, Whisper), vision (YuNet), audio, text (wordfreq), llm, workspace
  - `ui/`: Streamlit view (thin)
  - `main.py` (Streamlit entry), `config.py` (the only env reader), `bootstrap.py` (composition root)
- `tests/`: `unit/`, `integration/`, `fixtures/` (synthetic data only)
- `scripts/`: `calibrate.py`, `leak_check.py`, `fetch_models.sh`, `redeploy.sh` (SSM, used by CI),
  `ecr_retag.sh` (moves the `current` / `previous` image tags)
- `models/` (git-ignored, fetched by `scripts/fetch_models.sh`), `data/` (git-ignored)
- `deploy/`: `compose.yaml` (app + caddy, used on the server), `Caddyfile`, `update.sh` (runs on the server)
- `infra/`: OpenTofu root (single environment)
- `.github/workflows/`: `ci.yml`, `deploy.yml`
- `Dockerfile`, `requirements.txt`, `pyproject.toml`, `.env.example`, `README.md`

## Local development

```bash
python -m venv .venv && .venv/Scripts/activate      # Windows; source .venv/bin/activate elsewhere
pip install -r requirements.txt
cp .env.example .env                                 # add the LLM API key
streamlit run app/main.py
```

Sample data lives in `data/` (git-ignored) and is only used locally.

## Container

- `Dockerfile`: python:3.12-slim, `apt-get install ffmpeg`, install requirements, copy `app/`, non-root user,
  `EXPOSE 8501`, healthcheck on `/_stcore/health`.
- Streamlit settings: `server.maxUploadSize=500` (MB; the largest sample is 340 MB), headless, no usage stats.
  Streamlit holds an upload in memory, so the app writes it to the per-run temp folder at once and drops
  the in-memory copy before analysis.

## Infrastructure (`infra/`)

Single environment, single box. State is **local** (`terraform.tfstate`, git-ignored): one operator and a
short-lived stack, so a remote state bucket isn't worth the setup time.

Resources:
1. Minimal VPC: one public subnet, internet gateway, route table.
2. Security group: inbound 80 and 443 only. No port 22.
3. EC2 `t3.large`, Amazon Linux 2023, 40 GB gp3, Elastic IP, tag `Name=class-review-app`.
4. Instance IAM role: `AmazonSSMManagedInstanceCore`, ECR pull, read the `/class-review/*` SSM parameters.
5. User-data: install Docker + compose plugin, write `/opt/class-review/` (compose.yaml, Caddyfile,
   update.sh, deploy.env), start Caddy, then run `update.sh`. `update.sh` (also run by every deploy) reads
   the LLM key from SSM into `/opt/class-review/.env` (an empty `.env` if the key does not exist yet, so the
   key can be added later), logs in to ECR, pulls the `current` image and restarts the stack.
6. ECR repository `class-review` (scan on push; lifecycle: keep the last 10 images).
7. Route 53 `A` record `class-review.rameesmuhammed.com` → the Elastic IP (zone looked up by name).
8. GitHub OIDC provider (`token.actions.githubusercontent.com`) and a deploy role trusted **only** for
   `main` of this repo. The repo's tokens use GitHub's immutable subject format, so the trusted subject is
   `repo:rameeszone@12405189/class-review@1479599268:ref:refs/heads/main` (public GitHub owner and repo
   IDs; check with `gh api repos/rameeszone/class-review/actions/oidc/customization/sub`). Allowed to: push to this ECR repo,
   `ssm:SendCommand` on the tagged instance, `ssm:GetCommandInvocation`, `ec2:DescribeInstances`.
9. SSM SecureString `/class-review/llm-api-key`: created by hand once with the CLI (the value never goes
   into OpenTofu state or the repo).

```bash
export AWS_PROFILE=class-review
cd infra && tofu init && tofu plan          # review the plan
tofu apply                                  # only after the owner approves (it costs money)
```

**Applying or destroying anything needs the owner's approval.**

## CI (`.github/workflows/ci.yml`)

On pull requests to `main`: ruff, pytest, and a Docker build smoke test.

## Deploy (`.github/workflows/deploy.yml`)

On push to `main` (one deploy at a time, via `concurrency`):
1. Assume the deploy role via OIDC (`permissions: id-token: write`).
2. Build the image, tag it with the commit SHA, push to ECR.
3. Keep the currently running image as `previous`, then point `current` at the new SHA.
4. `scripts/redeploy.sh`: SSM `send-command` → `/opt/class-review/update.sh` (refresh `.env`, ECR login,
   `docker compose pull app`, `up -d`), wait for the command, fail the step if it didn't succeed.
   Tags are moved with `scripts/ecr_retag.sh` (no image pull/push needed).
   The account ID is masked in the (public) workflow logs.
5. Health check `https://class-review.rameesmuhammed.com/_stcore/health` with retries.
6. If unhealthy: point `current` back at `previous`, redeploy, and fail the job.

## Secrets

| Secret | Local | AWS |
|---|---|---|
| LLM API key | `.env` (git-ignored) | SSM SecureString `/class-review/llm-api-key` |
| AWS access | `class-review` CLI profile | OIDC role for CI, instance role for the server |

## Teardown

After the organisers have evaluated the submission: `cd infra && tofu destroy`. Nothing else is left behind.
