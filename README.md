# app-carevion-cost-sim

Carevion Infusion PMPM Cost Control — Executive Dashboard (Streamlit) plus the
underlying pipeline (`main.py` + numbered steps) that populates the analytics
tables from claims data.

## Layout

```
app-carevion-cost-sim/        # APP_NAME — must match TOML entry in devops repo
  docker-service/
    frontend/                 # Streamlit app + pipeline scripts (the only runtime service)
      Dockerfile
      requirements.txt
      app.py                  # dashboard
      main.py                 # pipeline orchestrator (01 -> 07)
      01_setup_schema.py ... 07_llm_memo.py
      config.py
    docker-compose.yml
    appspec.yml               # CodeDeploy hooks
    build-and-push.sh         # builds image, rewrites compose file for deploy
    scripts/                  # CodeDeploy lifecycle scripts (leave as-is)
buildspec.yml                 # CodeBuild entrypoint (leave as-is)
config/                       # SSM payload templates for DevOps (NOT committed with values)
```

## Runtime ports

- Container: `8805` (Streamlit)
- Host: `7117` (mapped by `docker-compose.yml`)

## Local smoke test

```
cd app-carevion-cost-sim/docker-service
docker compose build frontend
DB_HOST=... DB_PORT=5432 DB_NAME=... DB_USER=... DB_PASSWORD=... \
  docker compose up frontend
# open http://localhost:7117
```

## Deployment (CareVion DevOps flow)

Follow `sample-app-python/docs/ec2_application/README.md` in the original
sample repo. Short version:

1. Hand DevOps this repo + the filled-in `config/app-carevion-cost-sim.dev.frontend.dat`.
2. DevOps adds a section to `cvion_codebuild_v1.0.toml` with
   `deployment_tag_value = "CostSimAppServer"` (or cohabits on an existing tag).
3. DevOps runs the pipeline/instance/subdomain generators; pushes SSM params
   from the `.dat` file.
4. Pushes to this repo trigger CodeBuild -> ECR -> CodeDeploy -> EC2.

## Env vars (sourced from SSM at start_application.sh time)

See `config/app-carevion-cost-sim.dev.frontend.dat.example` for the full list.
