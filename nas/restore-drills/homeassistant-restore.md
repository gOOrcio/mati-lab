# Restore drill: Home Assistant (HAOS) from a NAS backup

Goal: prove that the daily encrypted HA backup on the NAS can rebuild a working HA,
**without touching the production Pi 4**. Run quarterly, or after any backup-config change.

## Prerequisites

- Encryption key from PM `homelab/home-assistant/backup-encryption-key` (owner types it in).
- The latest backup from NAS `bulk/backups/homeassistant/` (HA `nas_backups` mount). Copy it to the dev PC.
- Proxmox host `192.168.1.184`. Use an isolated VM network/VLAN, or the bridge with the VM's NIC **disconnected after
  restore**, so the clone never talks to the Zigbee dongle, MQTT clients, HomeKit or the Apple TV.

## Steps

1. Create a throwaway VM from the official HAOS `qcow2` (generic x86-64), with 2 vCPU, 4 GB RAM and UEFI.
2. Boot it and open `http://<vm-ip>:8123`. On onboarding choose **Restore from backup**, upload the backup and enter
   the key.
3. Time the restore. When HA is up, **disconnect the VM network** (or firewall it) before integrations start acting:
   - the HomeKit bridge must not advertise, so pause or stop the VM before Apple Home sees a duplicate
   - govee2mqtt, Daikin and Dreame cloud integrations would control real devices
4. Verify:
   - automations, scripts, helpers and dashboards are present
   - `/share/zigbee2mqtt/configuration.yaml` holds the network key
   - Alarmo config (`.storage/alarmo`)
   - Better Thermostat entries
   - history and the energy dashboard
5. Delete the VM. Record the date, the backup used, the restore time and any gaps in the log below.

## Log

| Date | Backup | Restore time | Result / gaps |
|---|---|---|---|
