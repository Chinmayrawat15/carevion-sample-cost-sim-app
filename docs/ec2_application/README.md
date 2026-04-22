# Deploying a Docker Application to EC2 (CareVion DevOps Flow)

This README describes the standard CareVion process to deploy a Dockerized application onto an EC2 instance using DevOps-managed CodeBuild/CloudFormation pipelines. The process is **TOML-driven** and scripts are **generated** from TOML configuration.

---

## Overview (what you are doing)

1. Create the application repo (based on the sample app).
2. Request DevOps to onboard/deploy it.
3. DevOps adds the app to the central **CodeBuild pipeline TOML** and generates the dev pipeline scripts.
4. If needed, create an EC2 instance that the pipeline can deploy to (selected by **deployment tag**).
5. Provision a subdomain to route traffic to that instance/service.

**Key concept:** Deployments target EC2 instances using the tag configured as `deployment_tag_value`. An EC2 instance with this tag must exist for deployments to succeed.

---

## 1) Create your application

Create an app using:
- https://github.com/CareVion/sample-app-python

**Reasoning:** Using the sample app helps ensure your repo layout and Docker/pipeline expectations match existing conventions.

---

## 2) Request DevOps to deploy

Request DevOps to onboard and deploy your application.

**Reasoning:** DevOps manages the shared pipeline templates, script generation, and AWS infrastructure wiring.

---

## 3) CodeBuild pipeline onboarding (TOML + dev pipeline generation)

### 3.1 Add the application to the pipeline TOML

DevOps adds your application to:
- https://github.com/CareVion/devops/blob/main/aws/projects/codebuild/template_pipelines/cvion_codebuild_v1.0.toml

Instructions:
- Replicate an existing application section in the TOML and modify it for your app.
- Set the deployment tag (example):
  - `deployment_tag_value = "ClariphiAppServer"`

**Reasoning:** `deployment_tag_value` is the tag the deploy process uses to find the target EC2 instance.

### 3.2 Generate the dev pipelines

cd /home/ec2-user/gitrepo/devops/aws/projects/codebuild/template_pipelines
./generate_dev_pipelines.sh

cd dev
./create_dev_codebuild_app-carevion-clariphi.sh


## 4) EC2 Instance Creation 

This step is neeed to create the instance unless the applications are cohabiting on an exsiting instance ( Tag needed - eg DeploymentTarget = ExistingAppServer) . Then this step can be  skipped
Edit the toml to add section for the instance ( dev_cvion_ec2_instance.toml ) with proper tag assignment in deployment_tag_value = "ClariphiAppServer" to be associated from the pipeline created in the step above

cd /home/ec2-user/gitrepo/devops/aws/projects/ec2_deployment_instance/main
./create_ec2_codebuild_dev_instance.sh
this creates a new script in dev_generated directory
create_dev_ec2instance_app-carevion-clariphi.sh
Execute it - ./create_dev_ec2instance_app-carevion-clariphi.sh
The instance is created/updated
The script finds the pipeline/profile associated with the configured tag
The instance is associated with that profile so deployments have the required permissions
## 5) Provision a subdomain for the application
After the instance exists, map a subdomain so the service is reachable.

### 5.1 Add your app to the subdomain TOML
Go to:

cd /home/ec2-user/gitrepo/devops/aws/projects/subdomainprovision_codebuild/main
Edit:

dev_subdomain.toml
Instructions:

Replicate an existing section for your app
Set:
port (the port your app listens on)
priority (currently unused; keep consistent with existing entries)
Configure backend and/or frontend:
at least one must be provided
add additional sections if you need more backend/frontend entries
Reasoning: This step provisions routing/DNS mapping from a subdomain to the instance/service port.

### 5.2 Generate and run the subdomain provisioning script
Generate:

./generate_subdomain_callers_dev.sh
Run the generated script:

cd dev_generated
./provision_subdomain_dev_clariphi.sh
Recovery: if an instance goes down
If the EC2 instance is terminated/unhealthy:

Recreate the instance (repeat Step 4)
Re-run subdomain provisioning (repeat Step 5)
Reasoning: A replacement instance must be re-associated and routing may need to be re-applied.

## 6) Debugging/Environment /Restarting applications on EC2

All configuration for EC2 is maintained in SSM parameters.
Various use case example are handled by scripts in 
https://github.com/CareVion/common_py_utils/tree/main/app_config_store/utils



Example https://github.com/CareVion/common_py_utils/blob/main/app_config_store/utils/load_dev_sample_app_service_to_ssm.sh
#!/bin/bash

# Example: Call script to load sample service-specific config
./load_ssm_from_config_service.sh app-unified-agentic-search dev backend ./config/sample_backend.dev.dat


This script loads the the envs in the file  config/sample_backend.dev.dat to SSM.
eg if the variable in the file was say DBCONNECTION. It will be stored in the SSM as /app-unified-agentic-search/services/backend/DBCONNECTION with the specified value from the file.

The developer provides all envs for a application for all services ( eg frontend, backend , middle tier ) etc to devops person who uses utility script liek above to load this . Note that its per service. The EC2 code deployment process has a start application script which will download env variables for an application. It does so by lookign at the docker-compose.yml for that app and using the service name and the app_name to download the SSM to files. eg app.backend.env, app.frontend.env. It then edits docker-compose.yml to inclue these files and then starts the container.a
eg 
Locate the EC2 instance with the tag DeploymentTarget = ClariphiAppServer
ssh
cd /opt/carevion/app-carevion-clariphi/env  
ec2-user@ip-172-31-41-68 env]$ ls -latr
total 8
drwxr-xr-x 2 root root  97 Mar 17 12:29 .
-rw-r--r-- 1 root root 478 Mar 19 11:10 app-carevion-clariphi.dev.backend.env
-rw-r--r-- 1 root root 302 Mar 19 11:10 app-carevion-clariphi.dev.frontend.env
cd /opt/carevion/app-carevion-clariphi
cat docker-compose.yml

[ec2-user@ip-172-31-41-68 app-carevion-clariphi]$ cat docker-compose.yml
services:
  backend:
    container_name: app-carevion-clariphi_backend
    ports:
      - "7103:8000"
    environment:
      - PYTHONUNBUFFERED=1
      - PYTHONPATH=/app
    restart: on-failure
    logging:
      driver: "json-file"
      options:
        max-size: "10m"
        max-file: "3"
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
      interval: 60s
      timeout: 10s
      retries: 3
      start_period: 42s
    command: ["uv", "run", "fastapi", "dev", "--host", "0.0.0.0", "app"]
    image: 974445238015.dkr.ecr.us-east-1.amazonaws.com/carevion-sandbox-ecr:app-carevion-clariphi-backend-89776fc
    env_file:
      - /opt/carevion/app-carevion-clariphi/env/app-carevion-clariphi.dev.backend.env
  frontend:
    container_name: app-carevion-clariphi_frontend
    ports:
      - "7105:8501"
    restart: on-failure
    logging:
      driver: "json-file"
      options:
        max-size: "10m"
        max-file: "3"
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8501/"]
      interval: 60s
      timeout: 10s
      retries: 3
      start_period: 30s
    command: ["uv", "run", "streamlit", "run", "app/app.py"]
    image: 974445238015.dkr.ecr.us-east-1.amazonaws.com/carevion-sandbox-ecr:app-carevion-clariphi-frontend-89776fc
    env_file:
      - /opt/carevion/app-carevion-clariphi/env/app-carevion-clariphi.dev.frontend.env



### 5.1 Restarting app after loading envs

If new envs are loaded for some reason liek app failing or new envs ( after the codebuild is done and application is failing ) , then you can use life cycle scripts to stop and start application.

cd /opt/carevion/app-carevion-clariphi/deployment
ls -latr
drwxr-xr-x 4 root root 88 Mar 17 12:29 d-0JO8LT6EI
drwxr-xr-x 4 root root 88 Mar 17 14:29 d-XOOURK9EI
drwxr-xr-x 5 root root 63 Mar 19 11:10 .
drwxr-xr-x 4 root root 88 Mar 19 11:10 d-NDE7CUHFI

cd d-NDE7CUHFI
./stop_application.sh
sudo ./start_application.sh

### 5.2 Lambda Envs

MNR has lambda envs. which do not have a service name.
So no service or app is included.
Config file
CVION_LMR_API_URL=https://apilmr.carevion.cloud

Entry in  SSM
Key CVION_LMR_API_URL
Value https://apilmr.carevion.cloud

Its better to name the variable lambda specific to avoid conflict .
for eg CVION_LMR_OPENAI_KEY is better than CVION_OPENAI_KEY as this may be common to other lambdas and of models needs to be different , this can cause conflict and need changes later.



