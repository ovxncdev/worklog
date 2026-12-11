# AWS EC2 deployment and rollback strategy

**Status: a plan, not a record.** Worklog has not been deployed to AWS or
anywhere else. No AWS resource has been created, and no command on this
page has been run. The repository contains no deployment automation. This
is the strategy that would be followed, written against the files that
exist, with the changes it would need called out.

The assessment asks for a strategy. Building and paying for the
infrastructure is outside the scope of this project.

## Target

One EC2 instance running the existing Docker Compose stack, behind an
Application Load Balancer that provides HTTPS.

```mermaid
flowchart LR
    user["Browser"] -- "HTTPS 443" --> alb["Application Load Balancer<br/>ACM certificate"]
    subgraph vpc["VPC"]
        alb -- "HTTP 8080<br/>(security group: ALB only)" --> nginx
        subgraph ec2["EC2 instance (Docker Compose)"]
            nginx["frontend (Nginx)"] --> api["backend (FastAPI)"]
            api --> pg[("postgres<br/>EBS volume")]
            api --> redis[("redis")]
        end
    end
    ec2 -. "nightly pg_dump" .-> s3[("S3 bucket<br/>backups")]
```

| Decision | Choice | Why |
| --- | --- | --- |
| Compute | One EC2 instance, 2 vCPU / 4 GB (for example `t3.medium`), Amazon Linux 2023 or Ubuntu LTS | The stack is four small containers. Argon2id uses 64 MiB per sign-in in progress, so memory matters more than CPU |
| Runtime | Docker Engine and the Compose plugin; the same `compose.yaml` as locally | What is tested is what runs |
| HTTPS | Application Load Balancer with an ACM certificate; HTTP redirected to HTTPS | Managed certificates and renewal; nothing to add to the instance |
| Database | PostgreSQL in the stack, data on an encrypted EBS volume | Matches the tested setup. RDS would be the next step, not the first |
| Access | AWS Systems Manager Session Manager; no inbound SSH | No key pairs or open port 22 |
| Secrets | Generated on the instance by `scripts/new-env-files.sh` into `.env` (mode 600) | Same mechanism as locally; nothing in Git or in the image |
| Releases | Git tags, built on the instance | No registry exists in this project; see "Limits" |

### Security groups

| Group | Inbound | From |
| --- | --- | --- |
| Load balancer | 443, 80 | Internet |
| Instance | 8080 | The load balancer's security group only |
| Instance | nothing else | PostgreSQL, Redis and the backend port are never exposed |

## Changes the stack needs first

The current files are set up for a developer's machine. Three things must
change for this deployment, and none of them has been implemented or
tested:

1. **Port binding.** `compose.yaml` publishes the frontend on
   `127.0.0.1:8080`, which a load balancer cannot reach, and also publishes
   the backend on 8000 for local debugging. A production override would
   publish the frontend on the instance's interface and not publish the
   backend at all:

   ```yaml
   # compose.prod.yaml (proposed, not in the repository, not tested)
   services:
     migrate:
       environment:
         WORKLOG_ENVIRONMENT: production
     backend:
       environment:
         WORKLOG_ENVIRONMENT: production   # also turns off /api/docs
       ports: !reset []
     frontend:
       ports: !override
         - "8080:8080"
   ```

   Used as `docker compose -f compose.yaml -f compose.prod.yaml ...`.

2. **Real client addresses.** Behind a load balancer, Nginx sees the load
   balancer's address for every request, so per-IP login limiting would
   treat all users as one. Nginx needs `set_real_ip_from <VPC CIDR>;` and
   `real_ip_header X-Forwarded-For;` so that `$remote_addr`, which it
   passes to the backend as `X-Real-IP`, is the real client.

3. **Restart on boot.** The services already have
   `restart: unless-stopped`; Docker itself must be enabled as a system
   service.

## First deployment

1. Create the VPC resources, security groups, load balancer, certificate
   and DNS record. Target group: HTTP 8080, health check path
   `/api/health/ready` (it reports PostgreSQL and Redis reachability).
2. Launch the instance with an encrypted EBS volume and an instance role
   allowing Session Manager and writing to the backup bucket.
3. Install Docker and the Compose plugin; clone the repository; check out
   the release tag.
4. `sh scripts/new-env-files.sh`, then confirm `.env` is mode 600.
5. `docker compose -f compose.yaml -f compose.prod.yaml up --build --detach`
6. Verify (next section), then register the instance with the target group.

## Releasing a new version

```
1. Tag the release in Git (CI must be green on that commit).
2. On the instance:
   a. Back up the database (see below). Do not continue if it fails.
   b. Record the tag currently running:        git describe --tags
   c. Keep the current images for rollback:    docker tag worklog-backend  worklog-backend:previous
                                               docker tag worklog-migrate  worklog-migrate:previous
                                               docker tag worklog-frontend worklog-frontend:previous
   d. git fetch --tags && git checkout <new tag>
   e. docker compose -f compose.yaml -f compose.prod.yaml up --build --detach
3. Verify.
```

`up` runs the `migrate` container first, then replaces the backend and
frontend containers. Expect a few seconds during which requests fail:
there is one instance and no second copy to take traffic.

### Verification after every release

| Check | Expected |
| --- | --- |
| `docker compose ps` | `backend` and `frontend` healthy; `migrate` exited with 0 |
| `curl -s https://<host>/api/health/ready` | `200`, database and Redis `ok` |
| Load balancer target | Healthy |
| Sign in with a test account, open Overview, create and delete a task | Works |
| `docker compose logs --since 10m backend` | No unhandled errors |

## Rollback

Decide quickly: if verification fails and the cause is not obvious within
a few minutes, roll back first and investigate afterwards.

### Code only (no schema change in the release, or a compatible one)

```
git checkout <previous tag>
docker tag worklog-backend:previous  worklog-backend
docker tag worklog-migrate:previous  worklog-migrate
docker tag worklog-frontend:previous worklog-frontend
docker compose -f compose.yaml -f compose.prod.yaml up --detach --no-build
```

Re-tagging avoids a rebuild. Without the saved images,
`up --build --detach` on the previous tag rebuilds them, which takes a few
minutes.

### When the release included a migration

The database is the hard part of any rollback. The rule that keeps it
manageable: **every migration must leave the previous release working**
(add first, remove in a later release). Then code can be rolled back
without touching the schema.

- Both existing migrations satisfy this. The M5 index migration only adds
  an index; the previous code runs unchanged with it present.
- If a migration must really be undone, run its downgrade **with the new
  image, before** switching the code back, because only the new image
  contains that migration file:

  ```
  docker compose -f compose.yaml -f compose.prod.yaml run --rm migrate alembic downgrade <previous revision>
  ```

  Then do the code rollback above.
- If data was damaged, restore the backup taken in step 2a. Everything
  written since that backup is lost, so this is the last resort.

### Rollback of the whole instance

If the instance itself is broken: launch a new one from the same steps as
the first deployment, restore the latest database backup, and point the
target group at it.

## Backups

| What | How | Kept |
| --- | --- | --- |
| Database, logical | `docker compose exec -T postgres pg_dump -Fc` nightly and before every release, copied to a versioned, encrypted S3 bucket | 30 days |
| Volume | Daily EBS snapshot (Data Lifecycle Manager) | 7 days |
| Secrets (`.env`) | Not backed up with the data; stored separately (for example SSM Parameter Store, SecureString) | |

A backup that has never been restored is not known to work. Restore one
into a scratch instance before relying on the procedure.

Redis needs no backup: it holds only login attempt counters, which expire
within 15 minutes.

## Operations

- **Logs.** Containers log to stdout; ship them to CloudWatch Logs with
  Docker's `awslogs` driver or the CloudWatch agent. Database errors are
  logged without parameter values.
- **Alarms.** Unhealthy target count, 5xx rate at the load balancer, disk
  space on the data volume, instance status checks.
- **Patching.** Rebuild images regularly to pick up base-image updates;
  the CI audit job reports vulnerable dependencies.
- **Rotating the JWT secret** signs every user out.

## Limits of this strategy

- **Single instance, single availability zone.** Any failure of the
  instance, or any release, is downtime. Recovery is manual.
- **The database shares the instance.** It competes for memory and disk
  and is only as durable as the backups. Moving to RDS (Multi-AZ,
  point-in-time recovery) is the first improvement to make.
- **Built on the server.** Without a registry, a release is rebuilt on the
  instance, so "the image that passed CI" and "the image that runs" are
  built from the same commit and lockfiles but are not the same artefact.
  Pushing CI-built images to ECR and pulling them by digest would close
  that gap.
- **No horizontal scaling.** It could be added (several instances behind
  the load balancer, shared RDS and ElastiCache), since the backend keeps
  no state in memory. The login limiter's script uses two keys and would
  need a non-clustered Redis or a change.
- **Manual.** Every step above is typed by a person. Nothing here is
  automated or rehearsed.
