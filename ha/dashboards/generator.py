#!/usr/bin/env python3
"""ORIGINAL generator for the Dashboard (v1). Superseded by hand edits - dashboard-info.json (pulled from HA) is current.
Kept as a reference for the card patterns (mini-graph, statistics-graph, battery-state-card, ...)."""
import json

ROOMS = [("living_room", "Living Room", ["living_room_thermostat_left", "living_room_thermostat_right"], "salon"),
         ("bedroom", "Bedroom", ["bedroom_thermostat"], "sypialnia"),
         ("bathroom", "Bathroom", ["bathroom_thermostat"], None)]
OUTDOOR = "sensor.living_room_salon_climatecontrol_outdoor_temperature"   # Daikin outdoor unit, real reading
COLORS = {"living_room": "#e8a33d", "bedroom": "#5b8def", "bathroom": "#3fb6a8", "office": "#b07ee8", "outdoor": "#9aa0a6"}

def heading(t, icon=None, sub=False):
    h = {"type": "heading", "heading": t}
    if icon: h["icon"] = icon
    if sub: h["heading_style"] = "subtitle"
    return h

def tile(e, name=None, cols=6, **kw):
    c = {"type": "tile", "entity": e, "grid_options": {"columns": cols}, **kw}
    if name: c["name"] = name
    return c

def mg(entities, title=None, hours=24, pph=2, extra=None):
    c = {"type": "custom:mini-graph-card", "hours_to_show": hours, "points_per_hour": pph, "line_width": 2,
         "smoothing": True, "show": {"labels": True, "legend": True, "fill": False, "name": bool(title), "icon": False, "state": False},
         "entities": entities}
    if title: c["name"] = title
    if extra: c.update(extra)
    return c

def section(cards, span=1):
    s = {"type": "grid", "cards": cards}
    if span > 1: s["column_span"] = span
    return s

def daily_bars(stats, title, days=30):
    return {"type": "statistics-graph", "title": title, "entities": stats, "days_to_show": days,
            "period": "day", "chart_type": "bar", "stat_types": ["change"]}

# ---------- Home ----------
home = {"title": "Home", "path": "home", "icon": "mdi:home", "type": "sections", "max_columns": 4,
 "badges": [{"type": "entity", "entity": "person.mateusz_goral", "show_name": False},
            {"type": "entity", "entity": "person.kinga_grabowska", "show_name": False},
            {"type": "entity", "entity": "weather.warszawa"},
            {"type": "entity", "entity": OUTDOOR, "name": "Outside"},
            {"type": "entity", "entity": "sensor.warszawa_weather_alert", "name": "IMGW"}],
 "sections": [
  section([heading("Rooms now", "mdi:home-thermometer")] +
          sum([[tile(f"sensor.{r}_sensor_temperature", n, 4),
                tile(f"sensor.{r}_sensor_humidity", "Humidity", 4),
                tile(f"sensor.{r}_comfort_dew_point_perception", "Air", 4)] for r, n, _, _ in ROOMS], []) +
          [tile("sensor.study_gabinet_climatecontrol_room_temperature", "Matt's Office", 4),
           tile("sensor.bedroom_dyson_pm_2_5", "PM2.5 (bedroom)", 4),
           tile("sensor.bedroom_dyson_volatile_organic_compounds_index", "VOC", 4)], span=2),
  section([heading("Last 24 h", "mdi:chart-line"),
           mg([{"entity": f"sensor.{r}_sensor_temperature", "name": n, "color": COLORS[r]} for r, n, _, _ in ROOMS] +
              [{"entity": OUTDOOR, "name": "Outside", "color": COLORS["outdoor"], "y_axis": "secondary", "show_fill": False}],
              "Temperature °C"),
           mg([{"entity": f"sensor.{r}_sensor_humidity", "name": n, "color": COLORS[r]} for r, n, _, _ in ROOMS],
              "Humidity %", extra={"lower_bound": 15, "upper_bound": 70})], span=2),
  section([heading("Heating & cooling", "mdi:radiator")] +
          [tile(f"climate.{t}", None, 6) for _, _, trvs, _ in ROOMS for t in trvs] +
          [tile("climate.salon", "AC Salon", 4), tile("climate.sypialnia", "AC Sypialnia", 4), tile("climate.gabinet", "AC Gabinet", 4)], span=2),
  section([heading("Today", "mdi:calendar-today"),
           {"type": "custom:trash-card", "entities": ["calendar.global_waste_collection_schedule_warsaw"], "next_days": 7},
           {"type": "weather-forecast", "entity": "weather.warszawa", "forecast_type": "daily", "show_current": True, "show_forecast": True},
           {"type": "entities", "title": "Trams – Śliwice 03", "state_color": False, "entities": [
              {"entity": "sensor.global_line_18_from_1010_03", "name": "18", "format": "relative"},
              {"entity": "sensor.line_20_from_1010_03", "name": "20", "format": "relative"}]}], span=2),
  section([heading("What's on", "mdi:lightbulb-group"),
           {"type": "entity-filter", "card": {"type": "glance", "title": "Lights on", "show_state": False, "columns": 4},
            "entities": [{"entity": e} for e in ["light.salon_lampa", "light.kitchen_lights", "light.lazienka_lazienka_2", "light.toilet_toilet",
                         "light.przedpokoj_przedpokoj", "light.korytarz_korytarz", "light.sypialnia_sypialnia",
                         "light.rgbic_gaming_light_bars", "light.rgbic_tv_light_bars", "light.rgbic_tv_backlight"]],
            "conditions": [{"condition": "state", "state": "on"}]},
           {"type": "entity-filter", "card": {"type": "glance", "title": "Running", "columns": 4},
            "entities": ["fan.bedroom_dyson", "humidifier.bedroom_klarta_humea", "media_player.lg_webos_tv_oled65c12la",
                         "media_player.jbl_bar_1000", "vacuum.x40_ultra"],
            "conditions": [{"condition": "state", "state_not": "off"}, {"condition": "state", "state_not": "docked"},
                           {"condition": "state", "state_not": "unavailable"}, {"condition": "state", "state_not": "idle"}]},
           {"type": "glance", "title": "Blinds", "columns": 4, "entities": [
              {"entity": "cover.living_room_blind_center", "name": "LR centre"}, {"entity": "cover.living_room_blind_right", "name": "LR right"},
              {"entity": "cover.bedroom_blind_left", "name": "BR left"}, {"entity": "cover.bedroom_blind_right", "name": "BR right"}]}], span=2),
 ]}

# ---------- Climate ----------
climate_sections = []
for r, n, trvs, ac in ROOMS:
    ents = [{"entity": f"sensor.{r}_sensor_temperature", "name": "Room (T1)", "color": COLORS[r]}]
    for t in trvs:
        suf = " L" if t.endswith("left") else (" R" if t.endswith("right") else "")
        ents += [{"entity": f"climate.{t}", "attribute": "temperature", "name": f"Setpoint{suf}", "color": "#e05252", "show_fill": False},
                 {"entity": f"sensor.{t}_local_temperature", "name": f"At radiator{suf}", "show_fill": False}]
    cards = [heading(n, "mdi:thermometer"), mg(ents, "Room vs setpoint vs radiator", hours=48, pph=2)]
    cards.append(mg([{"entity": f"sensor.{t}_position", "name": "Valve" + (" L" if t.endswith("left") else " R" if t.endswith("right") else "")} for t in trvs],
                    "Valve opening %", hours=48, extra={"lower_bound": 0, "upper_bound": 100}))
    cards.append(mg([{"entity": f"sensor.{r}_sensor_humidity", "name": "Humidity %"},
                     {"entity": f"sensor.{r}_comfort_dew_point", "name": "Dew point °C", "y_axis": "secondary"}], "Humidity & dew point", hours=48))
    if ac:
        dev = {"salon": "living_room_salon", "sypialnia": "bedroom_sypialnia"}[ac]
        cards.append(daily_bars([f"sensor.{dev}_climatecontrol_heating_yearly_electrical_consumption",
                                 f"sensor.{dev}_climatecontrol_cooling_yearly_electrical_consumption"], f"AC {ac.capitalize()} – kWh/day", 14))
    climate_sections.append(section(cards))
climate_sections.append(section([heading("Matt's Office", "mdi:desk"),
    mg([{"entity": "sensor.study_gabinet_climatecontrol_room_temperature", "name": "Room (AC sensor)", "color": COLORS["office"]},
        {"entity": OUTDOOR, "name": "Outside", "color": COLORS["outdoor"], "y_axis": "secondary"}], "Temperature", hours=48),
    daily_bars(["sensor.study_gabinet_climatecontrol_heating_yearly_electrical_consumption",
                "sensor.study_gabinet_climatecontrol_cooling_yearly_electrical_consumption"], "AC Gabinet – kWh/day", 14)]))
climate = {"title": "Climate", "path": "climate", "icon": "mdi:thermostat", "type": "sections", "max_columns": 4, "sections": climate_sections}

# ---------- Air ----------
air = {"title": "Air", "path": "air", "icon": "mdi:air-filter", "type": "sections", "max_columns": 4, "sections": [
  section([heading("Bedroom air quality (Dyson)", "mdi:weather-dust"),
           mg([{"entity": "sensor.bedroom_dyson_pm_2_5", "name": "PM2.5"}, {"entity": "sensor.bedroom_dyson_pm_10", "name": "PM10"}],
              "Particulates µg/m³ – 7 days", hours=168, pph=1,
              extra={"color_thresholds": [{"value": 0, "color": "#3fb950"}, {"value": 25, "color": "#e3b341"}, {"value": 50, "color": "#f85149"}]}),
           mg([{"entity": "sensor.bedroom_dyson_volatile_organic_compounds_index", "name": "VOC"},
               {"entity": "sensor.bedroom_dyson_nitrogen_dioxide_index", "name": "NO₂"}], "VOC / NO₂ index – 7 days", hours=168, pph=1)], span=2),
  section([heading("Humidity – 7 days", "mdi:water-percent"),
           mg([{"entity": f"sensor.{r}_sensor_humidity", "name": n, "color": COLORS[r]} for r, n, _, _ in ROOMS] +
              [{"entity": "sensor.bedroom_dyson_humidity", "name": "Bedroom (Dyson)", "show_fill": False}],
              "Relative humidity %", hours=168, pph=1, extra={"lower_bound": 15, "upper_bound": 80}),
           mg([{"entity": f"sensor.{r}_comfort_absolute_humidity", "name": n, "color": COLORS[r]} for r, n, _, _ in ROOMS],
              "Absolute humidity g/m³", hours=168, pph=1),
           {"type": "history-graph", "title": "Klarta & Dyson running", "hours_to_show": 72,
            "entities": [{"entity": "humidifier.bedroom_klarta_humea", "name": "Klarta"}, {"entity": "fan.bedroom_dyson", "name": "Dyson"}]}], span=2),
  section([heading("Comfort", "mdi:emoticon-outline")] +
          sum([[tile(f"sensor.{r}_comfort_dew_point_perception", n, 6), tile(f"sensor.{r}_comfort_frost_risk", "Frost risk", 6)] for r, n, _, _ in ROOMS], []), span=2),
  section([heading("Weather warnings", "mdi:alert"),
           tile("sensor.warszawa_weather_alert", "IMGW alert", 12),
           {"type": "glance", "title": "Burze.dzis.net – active", "columns": 3, "entities": [
              {"entity": f"binary_sensor.global_burze_dzis_net_ostrzezenie_aktywne_{k}", "name": n} for k, n in
              [("burza", "Storm"), ("wiatr", "Wind"), ("opad", "Rain"), ("mroz", "Frost"), ("upal", "Heat"), ("traba", "Tornado")]]},
           tile("binary_sensor.global_burze_dzis_net_wyladowania_w_poblizu", "Lightning nearby", 12)], span=2),
]}

# ---------- Energy ----------
energy = {"title": "Energy", "path": "energy", "icon": "mdi:lightning-bolt", "type": "sections", "max_columns": 4, "sections": [
  section([heading("AC electricity", "mdi:air-conditioner"), {"type": "energy-date-selection"},
           {"type": "energy-devices-graph"}, {"type": "energy-devices-detail-graph"}], span=2),
  section([heading("Daily – last 30 days", "mdi:chart-bar"),
           daily_bars([f"sensor.{d}_climatecontrol_{m}_yearly_electrical_consumption" for d in ("living_room_salon", "bedroom_sypialnia", "study_gabinet") for m in ("heating", "cooling")],
                      "AC kWh/day (all units)", 30)], span=2),
]}

# ---------- System ----------
system = {"title": "System", "path": "system", "icon": "mdi:server", "type": "sections", "max_columns": 4, "sections": [
  section([heading("Batteries", "mdi:battery"),
           {"type": "custom:battery-state-card", "sort": ["state"], "collapse": 12,
            "colors": {"steps": [{"value": 25, "color": "var(--red-color)"}, {"value": 50, "color": "var(--amber-color)"}, {"value": 100, "color": "var(--green-color)"}]},
            "filter": {"include": [{"name": "attributes.device_class", "value": "battery"}],
                       "exclude": [{"name": "entity_id", "value": "*iphone*"}]},
            "bulk_rename": [{"from": " Battery"}, {"from": "Czujnik - ", "to": "Motion "}]}], span=2),
  section([heading("Consumables", "mdi:wrench-clock"),
           tile("sensor.bedroom_dyson_hepa_filter_life", "Dyson HEPA", 6), tile("sensor.bedroom_dyson_carbon_filter_life", "Dyson carbon", 6),
           tile("sensor.x40_ultra_main_brush_left", "Dreame main brush", 6), tile("sensor.x40_ultra_side_brush_left", "Dreame side brush", 6),
           tile("sensor.x40_ultra_filter_left", "Dreame filter", 6), tile("sensor.x40_ultra_sensor_dirty_left", "Dreame sensors", 6),
           tile("sensor.bedroom_klarta_humea_water_level", "Klarta water", 6), tile("sensor.bedroom_klarta_humea_filter_life", "Klarta filter", 6),
           tile("sensor.x40_ultra_total_cleaned_area", "Dreame total area", 6), tile("sensor.x40_ultra_total_cleaning_time", "Dreame total time", 6)], span=2),
  section([heading("Home Assistant", "mdi:home-assistant"),
           {"type": "entities", "state_color": True, "entities": [
              {"entity": "sensor.backup_last_successful_automatic_backup", "name": "Last backup", "format": "relative"},
              {"entity": "sensor.backup_next_scheduled_automatic_backup", "name": "Next backup", "format": "relative"},
              {"entity": "sensor.backup_last_successful_automatic_backup_size", "name": "Backup size"},
              {"entity": "sensor.zigbee2mqtt_bridge_version", "name": "Zigbee2MQTT"},
              {"entity": "binary_sensor.raspberry_pi_power_status", "name": "Pi power supply"}]},
           {"type": "entity-filter", "card": {"type": "entities", "title": "Updates available"},
            "entities": [], "conditions": [{"condition": "state", "state": "on"}], "show_empty": False,
            "_auto_updates": True}], span=2),
  section([heading("Automations – last run", "mdi:robot"),
           {"type": "entities", "state_color": True, "entities": "__AUTOMATIONS__"}], span=2),
]}

config = {"title": "Home", "views": [home, climate, air, energy, system]}

if __name__ == "__main__":
    print(json.dumps(config))
