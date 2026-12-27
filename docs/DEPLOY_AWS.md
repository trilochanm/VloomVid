# Deploying TRELON on AWS (single EC2 server, Mumbai)

This guide puts the whole TRELON stack on **one EC2 server in Mumbai (`ap-south-1`)**, served at **https://trelonlabs.com**. The design is cheap to start (about ₹1,500–2,500/month) and uses the core AWS services interviewers ask about: IAM, EC2, VPC security groups, Elastic IP, S3, EBS snapshots, CloudWatch and Budgets.

```mermaid
flowchart LR
    U["Users"] -->|HTTPS 443| C["Caddy (auto HTTPS)"]
    subgraph EC2["EC2 t4g.small (Docker Compose)"]
        C -->|"/api/v1/*"| A["FastAPI api"]
        C -->|"everything else"| F["Next.js frontend"]
        A --> P[("PostgreSQL")]
        W["Video worker"] --> P
        A --> M[("media volume (videos)")]
        W --> M
    end
    W -->|"generate"| X["Fal / HeyGen / HF"]
    EC2 -->|"nightly pg_dump"| S3[("S3 backup bucket")]
    EC2 -->|"daily disk snapshot"| SNAP[("EBS snapshots")]
```

Files used by this guide (all in the repo):

| File | Purpose |
|---|---|
| `Dockerfile` | Backend image (API, worker, migrations) |
| `frontend/Dockerfile` | Next.js website image |
| `deploy/docker-compose.yml` | Runs Postgres, migrations, API, worker, website, Caddy |
| `deploy/Caddyfile` | HTTPS and routing for trelonlabs.com |
| `deploy/.env.example` | Template for production secrets |
| `deploy/backup-db.sh` | Nightly database backup to S3 |
| `deploy/deploy.sh` | Pull latest code, rebuild, and verify API health |
| `.github/workflows/ci.yml` | Runs backend tests, Postgres migrations, frontend build & compose checks on every PR/push |
| `.github/workflows/deploy.yml` | Automatically deploys `main` to EC2 via AWS OIDC + SSM after CI passes |

---

## Phase 1: Secure the AWS account (do this first)

1. **Sign in as root** at https://console.aws.amazon.com and **enable MFA** on the root user (top-right menu → *Security credentials*).
2. **Create your everyday admin login.** Open **IAM Identity Center**, enable it, create a user for yourself, and assign it the `AdministratorAccess` permission set. From now on, sign in with this user, not root.
3. **Set a budget alarm.** Open **Billing → Budgets → Create budget → Monthly cost budget**, amount **\$30**, with email alerts at 80% and 100%.
4. **Choose the region.** Switch the console region (top-right) to **Asia Pacific (Mumbai) ap-south-1**. Create everything below in this region.
5. **(Recommended) Apply for credits** at https://aws.amazon.com/activate.

---

## Phase 2: S3 bucket for backups

1. **S3 → Create bucket.** Name it, for example, `trelon-backups-<random>`. Keep **Block all public access** turned on, and enable **Bucket Versioning** and default **SSE-S3 encryption**.
2. In the bucket's **Management** tab, add a **lifecycle rule** for prefix `postgres/`: move objects to *Glacier Instant Retrieval* after 30 days and expire them after 180 days.

---

## Phase 3: IAM role for the server

This lets the server upload backups **without storing AWS keys on it**.

1. **IAM → Roles → Create role → AWS service → EC2.**
2. Attach the managed policy **`AmazonSSMManagedInstanceCore`**. This enables browser-based shell access through Session Manager.
3. Create the role as `trelon-ec2-role`. Then open it → **Add permissions → Create inline policy → JSON**:

   ```json
   {
     "Version": "2012-10-17",
     "Statement": [
       {
         "Effect": "Allow",
         "Action": ["s3:PutObject"],
         "Resource": "arn:aws:s3:::trelon-backups-<random>/postgres/*"
       }
     ]
   }
   ```

   Name it `trelon-backup-upload`. The server can only *add* backups and cannot read or delete them, which is the principle of least privilege.

---

## Phase 4: Launch the EC2 server

**EC2 → Launch instance:**

| Setting | Value |
|---|---|
| Name | `trelon-prod` |
| AMI | **Ubuntu Server 24.04 LTS**, architecture **64-bit (Arm)** |
| Instance type | **t4g.small** (2 vCPU, 2 GB RAM). Use `t4g.medium` if builds feel slow |
| Key pair | Create one (`trelon-key`, .pem) and keep it safe |
| Network | Default VPC, public subnet, auto-assign public IP **enabled** |
| Security group | New group `trelon-web` with the rules below |
| Storage | **30 GiB gp3**, encrypted |
| Advanced → IAM instance profile | `trelon-ec2-role` |

Security group inbound rules:

| Type | Port | Source |
|---|---|---|
| HTTP | 80 | `0.0.0.0/0` and `::/0` (needed for HTTPS certificate issuance and redirects) |
| HTTPS | 443 (TCP and UDP) | `0.0.0.0/0` and `::/0` |
| SSH | 22 | **My IP** only, or skip SSH entirely and use Session Manager |

> [!IMPORTANT]
> Never open port 5432 (Postgres), 8000 (API) or 3000 (website). Only Caddy is exposed. Everything else stays on Docker's private network.

**Elastic IP:** go to **EC2 → Elastic IPs → Allocate**, then **Associate** it with `trelon-prod`. This keeps the server's address fixed across restarts.

**Auto-recovery:** select the instance → **Actions → Monitor and troubleshoot → Manage CloudWatch alarms**. Create an alarm on **Status check failed (system)** with the action **Recover**.

---

## Phase 5: Point trelonlabs.com at the server

At your domain registrar (or in a **Route 53 hosted zone**, about \$0.50/month and a good AWS skill), create:

| Type | Name | Value |
|---|---|---|
| A | `@` (trelonlabs.com) | your Elastic IP |
| A | `www` | your Elastic IP |

Check it with `nslookup trelonlabs.com`. It must return the Elastic IP before you continue.

---

## Phase 6: Prepare the server

Connect with **EC2 → Connect → Session Manager** (or `ssh -i trelon-key.pem ubuntu@<elastic-ip>`), then run:

```bash
# Updates
sudo apt-get update && sudo apt-get -y upgrade

# 4 GB swap so image builds don't run out of memory on a 2 GB server
sudo fallocate -l 4G /swapfile && sudo chmod 600 /swapfile
sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab

# Docker Engine + Compose plugin (official repository)
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker ubuntu

# AWS CLI (for S3 backups)
sudo apt-get install -y unzip
curl -fsSL "https://awscli.amazonaws.com/awscli-exe-linux-aarch64.zip" -o awscliv2.zip
unzip -q awscliv2.zip && sudo ./aws/install && rm -rf aws awscliv2.zip
```

Log out and back in so the `docker` group applies, then check that `docker compose version` and `aws sts get-caller-identity` both work. The second should show `trelon-ec2-role`.

---

## Phase 7: Get the code onto the server

The repository is private on GitHub, so use a read-only **deploy key**:

```bash
ssh-keygen -t ed25519 -C "trelon-prod" -f ~/.ssh/github_deploy -N ""
cat ~/.ssh/github_deploy.pub
```

Add the printed key in **GitHub → repo → Settings → Deploy keys** (leave *write access* unchecked). Then:

```bash
cat >> ~/.ssh/config <<'EOF'
Host github.com
  IdentityFile ~/.ssh/github_deploy
EOF
git clone git@github.com:trilochanm/VloomVid.git ~/trelon
cd ~/trelon && chmod +x deploy/*.sh
```

---

## Phase 8: Configure secrets

```bash
cd ~/trelon/deploy
cp .env.example .env && chmod 600 .env
openssl rand -hex 24   # paste as POSTGRES_PASSWORD
openssl rand -hex 32   # paste as JWT_SECRET_KEY
nano .env
```

Fill in every value. Copy provider keys (Fal, Groq, Azure, etc.) from your local `.env`, but use **new** values for `POSTGRES_PASSWORD` and `JWT_SECRET_KEY`.

> [!CAUTION]
> Keep Razorpay **test** keys until you have done one full test payment on the live site. Switch to live keys only after that.

---

## Phase 9: Start TRELON

```bash
cd ~/trelon/deploy
docker compose up -d --build     # first build takes 10–15 minutes
docker compose ps                # all services "running"; migrate "exited (0)"
docker compose logs -f api worker caddy
```

Verify:

```bash
curl -s https://trelonlabs.com/api/v1/health    # {"status":"ok",...,"db":"ready"}
```

Then open https://trelonlabs.com in your browser.

**Create your admin account:** register normally on the site, then promote yourself:

```bash
docker compose run --rm api python scripts/provision_admin.py --email you@example.com --role superadmin --confirm
```

---

## Phase 10: Connect external services

| Service | What to set |
|---|---|
| **Razorpay** dashboard | Website: `https://trelonlabs.com`. Webhook URL: `https://trelonlabs.com/api/v1/billing/razorpay/webhook` with the same secret as `RAZORPAY_WEBHOOK_SECRET` |
| **Google Cloud Console** (OAuth client) | Add `https://trelonlabs.com` to **Authorized JavaScript origins** |
| **Email** | Password-reset links now point to `https://trelonlabs.com` through `PASSWORD_RESET_BASE_URL` |

---

## Phase 11: Backups

**Database → S3 (nightly):**

```bash
crontab -e
# add this line:
30 2 * * * /home/ubuntu/trelon/deploy/backup-db.sh >> /home/ubuntu/trelon-backup.log 2>&1
```

Run `./deploy/backup-db.sh` once by hand and confirm the file appears in the S3 bucket.

**Whole disk, including videos (daily):** open **EC2 → Lifecycle Manager → Create lifecycle policy → EBS snapshot policy**. Target the instance by tag `Name = trelon-prod`, schedule it **daily**, and **retain 7**.

**Test a restore at least once.** A backup you have never restored is not a backup:

```bash
aws s3 cp s3://<bucket>/postgres/<file>.sql.gz .   # needs s3:GetObject; run from your own admin login
gunzip -c <file>.sql.gz | docker compose exec -T db psql -U trelon -d trelon
```

---

## Phase 12: Automated CI/CD (GitHub Actions + AWS OIDC + SSM)

Every push to `main` automatically runs **CI** (backend tests, PostgreSQL 17 Alembic migrations, frontend typecheck/tests/build, and Docker Compose validation). When CI passes, **Deploy to AWS EC2** authenticates to AWS via **OIDC** (no static AWS keys) and runs `deploy/deploy.sh` on your EC2 server via **AWS Systems Manager (SSM)** (no SSH keys or open port 22).

### 1. Add GitHub as an OIDC Identity Provider in AWS

1. Open **IAM → Identity providers → Add provider**.
2. Choose **OpenID Connect**:
   - **Provider URL:** `https://token.actions.githubusercontent.com`
   - **Audience:** `sts.amazonaws.com`
3. Click **Add provider**.

### 2. Create the least-privilege IAM role for GitHub Actions

1. Open **IAM → Roles → Create role → Custom trust policy** and paste (replace `<AWS_ACCOUNT_ID>` with your 12-digit account ID):

   ```json
   {
     "Version": "2012-10-17",
     "Statement": [
       {
         "Effect": "Allow",
         "Principal": {
           "Federated": "arn:aws:iam::<AWS_ACCOUNT_ID>:oidc-provider/token.actions.githubusercontent.com"
         },
         "Action": "sts:AssumeRoleWithWebIdentity",
         "Condition": {
           "StringEquals": {
             "token.actions.githubusercontent.com:aud": "sts.amazonaws.com"
           },
           "StringLike": {
             "token.actions.githubusercontent.com:sub": [
               "repo:trilochanm/VloomVid:ref:refs/heads/main",
               "repo:trilochanm/VloomVid:environment:production"
             ]
           }
         }
       }
     ]
   }
   ```

2. Create the role as `trelon-github-deploy-role` (skip managed policies on step 2), then open it → **Add permissions → Create inline policy → JSON** (replace `<AWS_ACCOUNT_ID>` and `<EC2_INSTANCE_ID>`):

   ```json
   {
     "Version": "2012-10-17",
     "Statement": [
       {
         "Effect": "Allow",
         "Action": "ssm:SendCommand",
         "Resource": [
           "arn:aws:ec2:ap-south-1:<AWS_ACCOUNT_ID>:instance/<EC2_INSTANCE_ID>",
           "arn:aws:ssm:ap-south-1::document/AWS-RunShellScript"
         ]
       },
       {
         "Effect": "Allow",
         "Action": "ssm:GetCommandInvocation",
         "Resource": "*"
       }
     ]
   }
   ```

   Name it `trelon-ssm-deploy`. Copy the role's **ARN** (`arn:aws:iam::<AWS_ACCOUNT_ID>:role/trelon-github-deploy-role`).

### 3. Add GitHub environment & secrets

1. In GitHub, open **Settings → Environments → New environment** and name it `production` *(optional: enable "Required reviewers" if you want a manual approval click before production deploys)*.
2. Add two **Environment secrets** (or Repository secrets):

   | Secret name | Value |
   |---|---|
   | `AWS_DEPLOY_ROLE_ARN` | `arn:aws:iam::<AWS_ACCOUNT_ID>:role/trelon-github-deploy-role` |
   | `EC2_INSTANCE_ID` | Your EC2 instance ID, e.g. `i-0123456789abcdef0` |

### 4. Test it

Push a commit to `main` (or run **Actions → Deploy to AWS EC2 → Run workflow**). Watch the live logs in GitHub Actions — it will pull `main`, rebuild containers, run migrations, wait for the API health check, and verify `https://trelonlabs.com/api/v1/health`.

---

## Day-to-day operations

| Task | Command (in `~/trelon/deploy`) |
|---|---|
| Deploy latest code | `./deploy.sh` |
| See status | `docker compose ps` |
| Follow logs | `docker compose logs -f api worker` |
| Restart one service | `docker compose restart worker` |
| Open a database shell | `docker compose exec db psql -U trelon -d trelon` |
| Free disk space | `docker system prune -f` |

Check disk usage monthly with `df -h`. Generated videos accumulate in the `media` volume. When the disk passes about 70%, grow the EBS volume (**EC2 → Volumes → Modify**) or move video storage to S3 (see below).

---

## Monthly cost estimate (Mumbai, approximate)

| Item | USD/month |
|---|---|
| EC2 t4g.small (on-demand) | ~\$12–14 |
| EBS 30 GiB gp3 | ~\$3 |
| Public IPv4 (Elastic IP) | ~\$3.6 |
| EBS snapshots (7 daily, incremental) | ~\$1–3 |
| S3 backups | < \$1 |
| Data transfer out (first 100 GB/month free across AWS) | ~\$0–5 |
| **Total** | **~\$20–30 (≈ ₹1,700–2,500)** |

A 1-year **Compute Savings Plan** cuts the EC2 cost by about 30–40% once you're sure about the instance size.

---

## Growth path (when traffic grows)

1. **Videos → S3 + CloudFront.** Stop serving video files from the server's disk. This is the next code change to make.
2. **Database → Amazon RDS for PostgreSQL** (Multi-AZ when revenue justifies it). Restore from the latest `pg_dump`, then change `DATABASE_URL`.
3. **Containers → ECS Fargate** behind an Application Load Balancer, with images in **ECR** and deploys from **GitHub Actions**.
4. **Observability:** ship container logs to **CloudWatch Logs** and alarm on API 5xx errors.

Each step is a standard, interview-worthy AWS pattern, and none requires rewriting the app.
