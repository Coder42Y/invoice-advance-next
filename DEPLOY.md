# Local Docker deployment

This package uses a dedicated Compose project and binds the desk only to 127.0.0.1:8967. The API serves the React build and uses a private PostgreSQL service. The optional Node service calls Alibaba Cloud Model Studio. There is no public ingress, identity provider or payment connection.

## Start offline

Use Docker with Compose, OpenSSL and a POSIX shell. The first build downloads Linux base images, Python dependencies, npm dependencies, Poppler and Tesseract. Image builds need Internet access. Playback does not.

```sh
umask 077
test -f .env || printf 'POSTGRES_PASSWORD=%s\n' "$(openssl rand -hex 20)" > .env
docker compose up -d --build --wait db api
```

Keep this generated password with the database volume. Open [Recorded cases](http://127.0.0.1:8967/) using the left navigation. This mode includes the five recorded cases, document previews, timed playback, local desk commands, recalculation, approvals, audit, and JSON download. Fresh extraction, supplementary files and open-ended questions require Live.

## Optional live inference

Use a dedicated **Beijing** DashScope key available to the shell as DASHSCOPE_API_KEY. Never put the key in frontend code, the Dockerfile or a tracked file. This profile uses paid model calls. The local Pi login remains on the Mac.

```sh
test -n "$DASHSCOPE_API_KEY" && IA_REPLAY_ONLY=0 docker compose --profile live up -d --build --wait
```

Agent traffic stays on the Compose network except for requests to the configured provider. The default model is qwen3.7-plus. Only use the supplied fictional samples. Docker users with daemon access can inspect environment variables. Use the offline command again to return the API to recorded mode. Stop with `docker compose --profile live stop`. Database and file volumes remain intact.

## Verify

Open the recorded workspace. Review NT-24019 in CASE-002, select DN-NT-9044 and check the 9,000 KG evidence. Replay, pause, seek, and exit. See [the presentation script](DEMO.md). For automated checks with the project browser dependencies installed, use the following commands from the package root.

```sh
DESK_URL=http://127.0.0.1:8967/ python tests/review_browser.py
DESK_URL=http://127.0.0.1:8967/ python tests/commands_browser.py
```

## Portability

An ECS or EC2 host could run this Compose stack behind an SSH tunnel. Keep the localhost binding. A production deployment would need identity and access controls, secret management, durable storage, quotas and operational monitoring. The provided user selector simulates seven employees and cannot establish a real person's identity. No cloud resources are created by these steps.
