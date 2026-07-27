# Deployment

## Requirements

- Docker
- Docker Compose
- Discord Bot Token
- Lavalink

## Deploy

git pull origin main

docker compose up -d --build

## Verify

docker compose ps

docker compose logs --tail=100 discord-bot
