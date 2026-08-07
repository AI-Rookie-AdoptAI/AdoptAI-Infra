COMPOSE      = docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.local.yml
PROD_COMPOSE = docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.prod.yml

.PHONY: bootstrap sync local local-ml down logs prod-config

bootstrap:  ## INFRA와 같은 상위 폴더에 BE/FE/STT/VISION 레포 clone
	./scripts/bootstrap.sh

sync:       ## 모든 레포(BE/FE/STT/VISION + infra) git pull --rebase
	./scripts/sync.sh

local:      ## BE + mock — BE/FE dev, no ML models needed
	$(COMPOSE) --profile mock up -d

local-ml:   ## BE + real STT/Vision (CPU inference) — integration testing
	$(COMPOSE) --profile ml up -d

down:
	$(COMPOSE) --profile mock --profile ml down

logs:
	$(COMPOSE) --profile mock --profile ml logs -f

prod-config: ## Render prod compose config for review — no containers started
	@./scripts/validate-versions.sh deploy/versions.env
	$(PROD_COMPOSE) --env-file deploy/versions.env --profile ml config
