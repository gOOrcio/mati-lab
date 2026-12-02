# Home Assistant (HAOS on the Pi 4, 192.168.1.155). HA is the source of truth for its config:
# automations are edited in the HA UI / API, then pulled here for history.
HA ?= root@192.168.1.155

.PHONY: pull pull-dashboard push-dashboard
pull: ## Copy HA YAML config (no secrets.yaml) + a redacted Zigbee2MQTT config into this repo
	@for f in configuration.yaml automations.yaml scenes.yaml scripts.yaml; do \
		scp -q $(HA):/config/$$f config/$$f && echo "pulled config/$$f"; done
	@ssh $(HA) 'cat /share/zigbee2mqtt/configuration.yaml' | python3 -I -c 'import sys,re; t=sys.stdin.read(); t=re.sub(r"(  network_key:)\n(    - .*\n)+", r"\1 <in HA backups: /share/zigbee2mqtt/configuration.yaml>\n", t); t=re.sub(r"^(  (?:pan_id|ext_pan_id|password):).*$$", r"\1 <redacted>", t, flags=re.M); sys.stdout.write(t)' > zigbee2mqtt/configuration.redacted.yaml
	@echo "pulled zigbee2mqtt/configuration.redacted.yaml (network key, PAN ids, MQTT password redacted)"
	@git status --short .

pull-dashboard: ## Pull the default 'Dashboard' (dashboard-info) Lovelace config into dashboards/
	python3 dashboards/dashboard.py pull
	HA_DASHBOARD=dashboard-dreame python3 dashboards/dashboard.py pull

push-dashboard: ## Push dashboards/dashboard-info.json back to HA (overwrites UI edits!)
	python3 dashboards/dashboard.py push
