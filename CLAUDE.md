# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

# Home Assistant (HA) Integration Development Standards

## 1. Context7 Documentation Rules
- Always use the Context7 MCP server to fetch version-accurate API references and code snippets before generating or modifying code that uses external libraries. Do not rely on base training data for fast-evolving frameworks.
- If asked to implement or modify features using frameworks like Home Assistant Core or auxiliary dependencies, always precede your response by invoking the Context7 tools.
- Append "use context7" to your planning steps if you need to research the latest documentation.
- Before writing or editing any Python file under `custom_components/wattpilot_flex/`, query Context7 for each Home Assistant API the change touches, unless that API was already checked in this session. A `PreToolUse` hook in `.claude/settings.local.json` fires on `Edit`/`Write` of those files as a reminder.
- The server is defined in a local `.mcp.json` at the repo root. The file is git-ignored on purpose and never committed, and is enabled through `enabledMcpjsonServers` in `.claude/settings.local.json`. It reads its key from the `CONTEXT7_API_KEY` environment variable. Never write the key into the file.
- Known library IDs. Pass these straight to `query-docs` and skip `resolve-library-id`:
  - `/home-assistant/developers.home-assistant`: the HA developer docs, covering integrations, `DataUpdateCoordinator`, config/options flows, entities, the quality scale and translations. Use this one first.
  - `/home-assistant/core`: HA Core source, for exact signatures and behaviour.
  - `/home-assistant/home-assistant.io`: user-facing docs, for YAML/UI behaviour, recorder, statistics and energy.

## 2. Architectural Guardrails
- **The Async Iron Law:** Never allow blocking code (e.g., `requests`, `time.sleep`, or synchronous file reads) in the main thread. Always wrap synchronous device calls in `await hass.async_add_executor_job()` or rewrite them natively using `aiohttp` or `asyncio`.
- **Data Coordination:** Always scaffold the integration using a central `DataUpdateCoordinator`. Individual entities must inherit from `CoordinatorEntity` and pull states from the coordinator's cached data, rather than querying the API directly to prevent rate-limiting.
- **UI-Driven Configuration:** Do not write YAML parsing routines. Generate UI-driven `ConfigFlow` components (`config_flow.py`) for initial setup, and change connection settings later through `async_step_reconfigure` rather than an `OptionsFlow` (this integration has no options flow — see the config-flow section below).
- **Client Library Separation:** All raw API-specific network code, parsing, and authentication handling must live in a separate third-party Python client library (declared in the `manifest.json` `requirements` array). The custom component code should only orchestrate state translation.
- **HACS Layout Compliance:** Ensure the repository follows HACS layout standards. The `manifest.json` must explicitly contain a valid `"version"` key and a `"codeowners"` list. Generate a `hacs.json` file automatically in the project root.

## 3. Python Coding & Style Guidelines
- **Formatting:** Code must pass Ruff styling defaults with a 120-character line limit. Run `ruff format` and `ruff check --fix` before completing any file modification.
- **Import Conventions:** Order imports strictly by standard library, third-party, and then local modules. Ensure constants and dictionary keys are sorted alphabetically. Adhere strictly to Home Assistant's mandatory custom framework shortcut module bindings (e.g., import `homeassistant.util.dt` as `dt_util`).
- **Type Checking:** Every function signature must be fully typed (arguments and return types). Prefer concrete types over `Any` (some idiomatic HA `Any` remains — config-flow `user_input`, voluptuous schema dicts, raw-JSON payloads). Must pass strict (`mypy`-compliant) analysis; use `assert` to narrow types when Core context is ambiguous. Import and use structural types from the core (`HomeAssistant`, `ConfigEntry`, `DiscoveryInfoType`). Include a `py.typed` file in the package root to satisfy PEP-561 compliance.
- **Documentation:** Public methods must use Google-style docstrings. Comments must be complete sentences ending in a period.
- **Logging Restrictions:** Do not include the platform or domain name manually inside log strings (e.g., write `_LOGGER.error("Failed to connect")`, not `_LOGGER.error("[MyDomain] Failed to connect")`). Never log sensitive strings like API keys, tokens, or local passwords. Use `_LOGGER.debug` for developer diagnostics.
- **Native Constants:** Never hardcode states like `'on'`, `'off'`, `'unavailable'`, or metrics like `'C'`. Always import and use native constants from `homeassistant.const` (e.g., `STATE_ON`, `STATE_OFF`, `STATE_UNAVAILABLE`, `UnitOfTemperature.CELSIUS`).
- **Entity Naming:** Do not assign a raw string to the `_attr_name` property of an entity. Set `_attr_has_entity_name = True` and use localized device naming keys via translation strings inside the `strings.json` file.
- **Exception Handling:** Wrap external Python client calls in `homeassistant.exceptions.HomeAssistantError` variations (like `ConfigEntryNotReady`) to trigger safe auto-retries and elegant user-facing UI dialogs.


## What This Is

A Home Assistant custom integration (HACS-distributed) that controls Fronius Wattpilot
wallbox / EV charging devices. It wraps the unofficial, reverse-engineered async
[`wattpilot-api`](https://pypi.org/project/wattpilot-api/) library, which talks to the
charger over a WebSocket (locally on the LAN, or via the go-e cloud). There is no official
Fronius API — everything is built on that community library and may break at any time.

This repo is [JimboHamez/ha_wattpilot_flex](https://github.com/JimboHamez/ha_wattpilot_flex), which was
renamed from `JimboHamez/wattpilot-HA` on 2026-09-29 (as `ha_wattpilot-flex`, then
`ha_wattpilot_flex` on 2026-10-08) and is no longer a GitHub fork. GitHub redirects
the old URLs, but all links use the new name, so keep it that way. The code began as a **downstream fork** of
[mk-maddin/wattpilot-HA](https://github.com/mk-maddin/wattpilot-HA) and has diverged substantially
(0.5.0 replaced the vendored synchronous `wattpilot` module with async `wattpilot-api`, plus
translated entities, discovery/reauth, quality-scale work, and human-scale entity units). Issues are
tracked in **this** repo, not upstream. Links to `mk-maddin/wattpilot-HA` are credit to the original
project, so leave them as they are.

**The domain is `wattpilot_flex`** (1.0.0 on; it was `wattpilot` up to 0.12.x). The HACS
default-catalog review asked for the change: `wattpilot` is upstream's domain, upstream is in the
catalog too, and two entries with one domain install into the same `custom_components/<domain>`
folder and overwrite each other. Never move back to `wattpilot`; `tests/test_const.py` guards it.
The move is documented for users in the README (*Moving from the `wattpilot` domain*) as a
delete-and-re-add. There is deliberately no automatic import of old `wattpilot` entries, because
that domain's entries may belong to upstream. Older names you will still see: the `devicefamily:
wattpilot` zeroconf matcher (the charger's own mDNS property, not the domain), `packages/wattpilot/`,
and history in `CHANGELOG.md` and `doc/`.

The installable component lives entirely in `custom_components/wattpilot_flex/`. Everything else
(`packages/`, `doc/`, `set_values_test.py`) is documentation, HA config examples,
or manual test scaffolding.

## Build / Test / Lint

There is no build step (it is an HA custom component, copied into `config/custom_components/`).

- **Tests** — the suite lives in `tests/`. Install with `pip install -r requirements_test.txt`
  and run `pytest`. Coverage is a **quality-scale rule (Silver, ≥95%)** — check it with
  `pytest --cov=custom_components.wattpilot_flex --cov-report=term-missing` before claiming a change is
  done. Layers:
  - `test_yaml_catalogs.py` / `test_const.py` — dependency-free (pyyaml + isolated `const.py`
    load); validate the data-driven entity catalogs and manifest/const consistency.
  - Everything else imports the integration (pulling in Home Assistant and the `wattpilot-api`
    client) and skips cleanly if those deps are absent. Roughly by target: `test_init.py` (entry
    setup/teardown and every failure branch), `test_utils.py`, `test_firmware.py`, `test_services.py`,
    `test_entity_base.py` (gating, availability, poll/push), `test_platform_setup.py` (the shared
    per-platform setup skeleton, parametrized over all seven), `test_platform_entities.py` (what each
    platform does with a value), `test_config_flow.py` / `test_options_flow.py`,
    `test_availability.py`, `test_diagnostics.py`, `test_icons.py`, `test_setup.py`.
  - `conftest.py` provides `MockCharger` / `mock_charger` / `make_charger` — a fake charger with
    an `all_properties` dict and a `set_property` recorder; use it instead of a live device.
  - Because the repo convention wraps every function in `try/except`, **the error branches are
    most of the uncovered surface**. The established way to reach them is to patch the collaborator
    the function calls (`patch("custom_components.wattpilot_flex.<module>.<helper>", side_effect=...)`)
    and assert on `caplog` — see `test_platform_setup.py` for the parametrized version.
  - `pytest.ini` sets `asyncio_mode = auto` and **enables** the
    `pytest-homeassistant-custom-component` plugin (it used to be disabled via `-p no:homeassistant`).
- **Static analysis** — `./scan.sh` runs bandit, semgrep, mypy and pip-audit in a `.venv`, scoped
  to `custom_components/wattpilot_flex`. (Its exclusion logic for the old vendored `wattpilot/` subtree
  is now a no-op — the subtree is gone.) The code is ruff-formatted and strict-mypy clean; keep it
  that way (`ruff format`, `ruff check`). `.github/workflows/test.yml` **gates** on this:
  `pytest --cov-fail-under=95`, `ruff format --check` + `ruff check`, and `mypy` run as three
  separate jobs, with ruff and mypy pinned so a new release cannot break `main` without a
  deliberate bump. `.github/workflows/security.yml` gates only on `pip-audit` (the `manifest.json`
  requirements); Bandit, Semgrep and Gitleaks are report-only and upload SARIF to the Security tab
  (skipped on fork PRs, whose token cannot write it). A false positive is suppressed in place: a
  `# nosemgrep: <rule> -- <reason>` comment (the job strips suppressed results from the SARIF, which
  code scanning would otherwise open as alerts), or a fingerprint in `.gitleaksignore`. Gitleaks
  scans committed history, so check a fix after committing, and never quote the flagged text in
  a comment, which `.gitleaksignore` itself once did. Every action is
  pinned to a commit SHA with its version in a comment, and every workflow declares `permissions:`.
  Dependabot (`.github/dependabot.yml`) bumps the pins, except `hacs/action` and
  `home-assistant/actions`, which are used from a branch head and bumped by hand. Pinning
  `hacs/action` freezes only its wrapper: its `action.yml` runs the floating
  `ghcr.io/hacs/action:main` image, which is pulled on every run, so a new HACS check (such as
  `integration_categories`, added 2026-10-19) applies without a bump and can fail the nightly run. `pytest` runs on Python 3.13 **and** 3.14: each installs the newest
  `pytest-homeassistant-custom-component` it can, so 3.14 tests the current Home Assistant and
  3.13 tests 2026.2, the last release that supports it (which keeps the `compat.py` fallbacks
  exercised). `mypy` runs on 3.14 only, against the current release's type hints, and fails
  against 2026.2, where `probatio` does not exist. Until 2026-10 CI only ran 3.13, so the suite
  had never seen a Home Assistant newer than 2026.2. The local `.venv` (and therefore
  `./scan.sh`'s mypy step) is still 3.13; check types in a 3.14 environment.
- **Manual/live check** — copy `custom_components/wattpilot_flex/` into a running HA, restart, and read
  the debug logs. The codebase logs verbosely under the `custom_components.wattpilot_flex` logger
  namespace — enable `logger` debug there to trace behaviour.
- **Live device scripts** — `tests/live_probe.py` (read-only property dump), `tests/live_e2e.py`
  (integration helpers, one idempotent no-op write), `tests/live_schedule.py` (decodes the three
  schedule properties, runs them through `validate_ranges`, and writes `sch_week` back **unchanged**
  — the one write that proves the charger takes the nested dict `build_schedule` produces; passed
  on the Flex, fw 43.4, 2026-09-11, with the charger echoing one `sch_week` push) and
  `tests/live_reconfigure.py` (read-only; the config flow's charger-facing reconfiguration logic)
  run against a physical charger using
  `wattpilot-api`, reading its address/password from a gitignored `.wp_test.json` (see
  `.wp_test.example.json`). Never log or commit those credentials. `live_reconfigure.py` exists
  because the identity guard only works if a real charger reports `sse` — it does (verified on a
  Flex, `sse=91111999`), but no mock can establish that. Note it deliberately sends **one wrong
  password** to check the `invalid_auth` path.
- `tests/live_actions.py` runs `set_next_trip` (with the host forced to Australia/Sydney) and
  `set_charging_schedule` (in the action UI's payload shape) through a real `hass` against the
  charger. Each writes back the value the charger already holds and reads it back, so it writes
  but changes nothing. It passed on the Flex on 2026-09-23, and again on 2026-10-08 against
  Home Assistant 2026.10.0 (Python 3.14) and 2026.2.3 (Python 3.13), with no deprecation reports.
- `tests/live_migration.py` is a pytest module run the same explicit way as `live_reauth.py`
  below, with the same socket setup. It lays out a 0.11.0-style registry (an IP-keyed entry,
  name-prefixed entities), sets it up against the physical charger, and checks that the entry and
  entities move to the serial with their entity ids and live values intact. It also runs the local
  config flow. It is read-only on the charger. It passed on the Flex (fw 43.4, serial 91111999) on
  2026-09-23.
- `tests/live_reauth.py` is the exception to the "live scripts are standalone" rule: it is a
  pytest module (run it explicitly — `pytest.ini`'s `python_files` does not match `live_*.py`,
  so a normal run skips it) that drives the real flows through a real `hass` against the
  physical charger. It needs the `socket_enabled` fixture **and** `pytest_socket.socket_allow_hosts`,
  because pytest-socket otherwise pins the allowlist to localhost. Caveat worth remembering: only
  its *reconfigure* test can detect the 0.8.0 entry-wiping bug — Home Assistant fires update
  listeners only when an entry actually changed, so a reauth that re-submits the same password
  changes nothing and triggers no listener.
- `set_values_test.py` (repo root) is a standalone manual script, ported to `wattpilot-api` and
  `.wp_test.json` alongside the `tests/live_*.py` scripts. It remains the reference for raw
  property values and the type-coercion order, but unlike those two it **writes real settings**
  (toggles battery boost, overwrites `acs`/`ocppcs`/`npd`/`ebv`/`cll`) — run it only against a
  charger you are happy to reconfigure.
- The integration `version` is set in `custom_components/wattpilot_flex/manifest.json` and must be
  bumped there for HACS releases.

## Architecture

### The `wattpilot-api` client library
The integration talks to the charger through the maintained **async** `wattpilot-api` package
(`manifest.json` requirements: `wattpilot-api>=1.4.0`), imported normally:
`from wattpilot_api import Wattpilot`. It is a plain pip dependency — there is **no vendored
library and no dynamic module loading** (both were removed in 0.5.0, along with the old
synchronous `wattpilot` module and its `websocket-client` thread).

Consequences to keep in mind when editing:
- The client is natively `asyncio`, and its property callbacks fire **on Home Assistant's own
  event loop** — no `run_coroutine_threadsafe` bridging, no executor jobs.
- The property dict is `charger.all_properties` (not `allProps`), and writes go through
  `await charger.set_property(id, value)` (not `send_update`).
- `charger.on_property_change(cb)` registers an async callback and **returns an unsubscribe
  function**, stored in the entry's runtime data and called on unload.
- Errors come from `wattpilot_api.exceptions` (`WattpilotError`, `AuthenticationError`);
  `utils.py::async_ConnectCharger` maps them onto HA's `ConfigEntryNotReady` / reauth.
- `set_property` coerces values against the client's `wattpilot.yaml`, which it **reads from disk
  lazily on the first write** — blocking, on the event loop, which HA reports. `async_setup_entry`
  therefore calls `utils.py::async_PreloadApiDefinition`, which reads the file in an executor
  (`_load_api_definition`, `@cache`d — the ~200 ms parse is paid by the first entry set up, not at
  import, and later entries get it for free) and puts the result in the client's private
  `_api_def_cache`. Both halves degrade to the old lazy load if the library renames anything. It is
  a workaround for an upstream lazy load; drop it if the client ever loads it without blocking.

All three manual scripts now use `wattpilot-api` and read charger details from a gitignored
`.wp_test.json`: `tests/live_probe.py` (read-only), `tests/live_e2e.py` (integration helpers, one
no-op write) and `set_values_test.py` (repo root), which stays the record of raw
property/coercion behaviour but genuinely writes settings — see the Build/Test/Lint note above.

### Data-driven entities (the core pattern)
Entities are **not hard-coded**. Each platform has a matching YAML catalog next to its Python
file (`sensor.yaml`, `switch.yaml`, `select.yaml`, `number.yaml`, `button.yaml`, `update.yaml`,
`binary_sensor.yaml`).
**To add or change an entity, edit the YAML** — you usually do not touch Python.
`sensor.yaml`'s header comment documents every supported field
(`source`, `id`, `uid`, `enum`, `firmware`, `variant`, `connection`, `value_id`, `namespace_id`,
`attribute_ids`, `attribute_props`, `value_props`, `default_state`, etc.).
The same fields are typed in `models.py::EntityDefinition`, which is what the code reads
(`entity_cfg` / `self._entity_cfg`). A new field goes in both places: `tests/test_yaml_catalogs.py`
fails on a catalog key `EntityDefinition` does not declare, so a misspelled field cannot be silently
ignored.

**Icons are the one exception to "edit the YAML".** They live in `icons.json`, keyed by platform
and then by the entity's translation key — `slugify(uid or id)`, the same key
`entities.py::__init__` assigns to `_attr_translation_key`. The catalogs no longer accept an
`icon:` field and no entity sets `_attr_icon`; Home Assistant serves `icons.json` and the
**frontend** resolves the icon per key, so an entity's state no longer carries an `icon`
attribute (quality-scale rule `icon-translations`). Adding an entity with an icon therefore means
touching both files — `tests/test_icons.py` fails on an orphaned key, a re-added YAML `icon:`, or
a non-`mdi:` value, and `tests/test_setup.py` asserts HA actually loads the file.

The setup skeleton itself is shared: **`catalog.py::async_setup_catalog_entities`** reads the
catalog (opened and parsed in an executor by `_read_catalog`, since `yaml.safe_load` cost ~0.3 s
per platform on the event loop), pulls the charger out of `entry.runtime_data`, builds one entity per definition and
calls `async_add_entities`. Each platform's `async_setup_entry` is a single call to it, passing
its entity class plus two knobs — `source` (a value source forced onto every definition;
`sensor` passes none, because its source varies per definition) and `required` (the keys a
definition must carry; only `update` extends the `("id", "source")` default). A definition whose
entity fails a gate sets `_init_failed` and is skipped there. Adding a platform means adding a
YAML catalog and an entity class, not another copy of the loop, plus the platform name in
`const.py::SUPPORTED_PLATFORMS` and in the `PLATFORMS` lists that `test_icons.py`,
`test_translations.py`, `test_yaml_catalogs.py` and `test_platform_setup.py` each hard-code (the
first three stay free of the integration import, so they cannot read `const.py`).

A `select` takes its options from a static dict (`options:`, slug-translated in `strings.json`),
or — `options_property:` — from a list property the charger reports (`clp` for the
`amp_preset` select). In the latter case `select.py` labels each raw value with itself, skips the
entity when the charger has no such list, resubscribes to that property so the options follow it,
and clears the selection (state unknown, at debug level) for a value with no option instead of
logging the error a static enum would.

A `sensor` with `schedule: true` (the three charging-schedule sensors) hands its object value to
`schedule.py::decode_schedule` instead of the base namespace handling: the state is the object's
`control` masked to the two known flag bits (so it always lands on an `enum` option), and the raw
`control`, both flags and the `HH:MM` windows become attributes. `schedule.py` is shared with the
`set_charging_schedule` service, which reads the current object, merges the supplied fields and
writes the whole thing back (`build_schedule`) — the charger cannot take a partial write of a
nested value. `async_SetChargerProp` passes a dict or list to the client as-is for that reason.

An entity's value `source` is one of:
- `property` — a key in `charger.all_properties` (the charger's live property dict). Push-capable.
- `attribute` — a Python attribute on the `Wattpilot` charger object (e.g. `carConnected`). Poll-only.
- `namespacelist` — an indexed item (`namespace_id`) inside a property that is a list of
  `SimpleNamespace` objects (e.g. RFID cards). `value_id` picks which namespace field is the state.

### Entity units: the charger's units are not the user's units
The charger reports raw ms / W / Wh. Several entities are presented in human-scale units, by two
different mechanisms — pick the right one:
- **`number.yaml` `factor:`** (raw charger units per entity unit). `number.py` divides the raw
  value by it on read and multiplies on write, so the charger still gets its native unit. Used
  because the *number* platform has unit converters only for a few device classes (temperature,
  reactive energy, volume flow rate) — **not** duration, energy or power. Current users:
  `fmt` (ms→min, 60000), `fte` (Wh→kWh, 1000), `fst` and `spl3` (W→kW, 1000).
  Caveat: this rescales the stored value, so changing a `factor:` is a breaking change for
  history and for any automation using the entity.
- **`sensor.yaml` `suggested_unit_of_measurement:`** — the sensor keeps its native unit and HA's
  own converter handles display, so long-term statistics stay continuous. Prefer this whenever
  the device class has a converter (the *sensor* platform has them for energy, power, and most
  others). Current users: `nrg` (W, shown kW); `eto`, `wh`, `cards_*`, `c0e`…`c9e`
  (Wh, shown kWh). Note extra state **attributes** (e.g. `nrg`'s `L1_Power`) are never
  unit-converted.

### Base entity: `entities.py::ChargerPlatformEntity`
All platform entities subclass this. It centralizes:
- `__init__` gating via `_check_firmware_supported` / `_check_variant_supported` (11 vs 22 kW) /
  `_check_connection_supported` (local vs cloud). Failing a check sets `_init_failed`, and the
  setup loop skips that entity (`if getattr(entity,'_init_failed', True): continue`).
- The `_state_attr` indirection: subclasses override which attribute holds the state
  (`sensor`/`number` use `_attr_native_value`; base uses `state`).
- Platform hooks subclasses override: `_init_platform_specific()` (extra `_attr_*` from cfg) and
  `_async_update_validate_platform_state()` (coerce/validate the raw value for that platform —
  e.g. switch maps true/false ↔ `STATE_ON`/`STATE_OFF` with optional `invert`).

### Push + poll hybrid update model
- **Push:** `__init__.py::async_setup_entry` registers an async callback with
  `charger.on_property_change(...)`, which calls `utils.py::async_PropertyUpdateHandler`. That
  handler **dispatches** the value over HA's dispatcher on a per-(entry, property) signal
  (`utils.py::property_update_signal`). Each `source: property` entity subscribes to its own
  signal in `entities.py::async_added_to_hass` (released via `async_on_remove`) and pushes the
  value into `async_local_push`. There is no central `push_entities` registry any more, and no
  cross-thread bridging — the callback already runs on the event loop.
- **Poll:** entities whose `should_poll` is true (attribute/namespacelist sources, or a
  property still at its default state) fall back to `async_local_poll`. Note the corollary: an
  entity whose real value happens to equal its `default_state` keeps polling.
- The same handler also **fires HA events** (`wattpilot_flex_property_message`) for properties listed
  in `const.py::EVENT_PROPS` (`ftt` only), and drives optional property-change debug logging.
  Events are recorded and reach every subscriber, so never add a secret there: `cak` (the go-e
  cloud API key) was in the list until the HACS review flagged it.
- **Availability:** the client reconnects its WebSocket on its own and exposes no
  connection-state callback, so `availability.py::ChargerConnectionMonitor` samples
  `connected` / `properties_initialized` every `const.py::AVAILABILITY_SCAN_INTERVAL` (5 s) and
  acts on *only transitions*. It logs one warning when the connection drops and one info when it
  returns (the quality-scale `log-when-unavailable` rule). It also sends
  `utils.py::connection_state_signal(entry_id)`, which every entity subscribes to in
  `async_added_to_hass` and answers by writing its state (`entity-unavailable`). That signal is
  the only way a push-updated entity learns of a drop: it reads `available` only when it writes,
  and the charger pushes nothing while offline, so until #52 such an entity kept its last value
  through an outage. `charger_available()` in the same module is the shared predicate, and
  `entities.py::available` checks the same two flags per entity, at debug level. The monitor is
  started in `async_setup_entry`. Its cancel callable is stored in
  `runtime_data.connection_monitor_cancel` and invoked on unload.

### Supporting older and newer Home Assistant releases: `compat.py`
`hacs.json` keeps a 2024.11 floor while current Home Assistant has moved on, so anything whose
API differs across that range goes through `compat.py`, which prefers the current API and falls
back to the old one:
- `vol`: `probatio` (Home Assistant's validation engine since 2026.9, whose type hints the flow
  and service schemas must satisfy), else `voluptuous`. Import `vol` from `.compat`, never
  `voluptuous` directly.
- `device_config_entry_ids(device)`: the device's single `config_entry_id` (2026.8+), else the
  `config_entries` set. Reading `config_entries` on a current release logs a deprecation warning
  every time and stops working in 2027.10.
The tests follow the same rule: look a device up with `async_get_device_by_identifier` where it
exists (`async_get_device` is deprecated and the harness raises on it), else `async_get_device`.
When the floor is raised past one of these, drop its fallback.

### Reading and writing charger values
Always go through the `utils.py` helpers rather than touching the charger object directly:
- Read: `GetChargerProp` / `async_GetChargerProp` (safe access into `charger.all_properties`).
- Write: `async_SetChargerProp` — it type-coerces the value (bool/int/float/str, honoring an
  optional `force_type` / the entity's `set_type`) before awaiting `charger.set_property`. The
  coercion order (explicit `force_type` → bool → int → float → str) mirrors
  `set_values_test.py`.

### Config, per-entry state, and services
- `config_flow.py` is a multi-step flow: connection type → local (IP + password) or cloud
  (serial + password), plus mDNS/zeroconf discovery, a reauth flow and a reconfigure flow.
  Schemas live in `configuration_schema.py`; `async_get_RECONFIGURE_*_SCHEMA` build the
  prefilled forms the reconfigure step shows.
- **There is no options flow**, and `entry.data` is the only store — nothing reads
  `entry.options`. The options flow was removed once `async_step_reconfigure` existed (they
  edited the same connection fields, and the quality scale expects connection settings to live
  in reconfigure). Do not reintroduce an `add_update_listener` that copies `entry.options` onto
  `entry.data`: the old `options_update_listener` did exactly that, and because update listeners
  fire on **any** entry change, it emptied `entry.data` every time reauth or reconfigure
  finished. `tests/test_config_flow.py` runs both flows against a fully set-up entry to keep
  that from coming back.
- **Identity is the charger's serial** (since 0.12.0). Config entries are keyed by it: the cloud
  step uses the serial the user types, and the local step uses the `sse` the charger reports
  after connecting (stored as `CONF_SERIAL`). Zeroconf uses the mDNS `serial`. Entity unique ids
  are `<serial>-<uid>` (`utils.py::charger_serial`). A charger that reports no serial falls back
  to the pre-0.12.0 scheme: the entry is keyed by its IP, and entities by the friendly name, else
  the IP (`utils.py::legacy_unique_prefix`). HA rules out both of those as unique-id sources.
  Two chargers left at the default name collided, and a rename orphaned every entity.
- **`migration.py` moves older installs over.** It runs from `async_setup_entry` after connecting
  and before the platforms load, because the serial is only known then, so it cannot be an
  `async_migrate_entry`. It renames `<legacy prefix>-<uid>` entities to `<serial>-<uid>`, keeping
  their entity ids and history. It re-keys an IP-keyed entry to the serial and stores
  `CONF_SERIAL`. Entities orphaned by an earlier rename, and an id that is already taken, are
  left alone. The same charger configured twice keeps its IP key and is logged. It is
  idempotent, and a failure is logged without blocking setup.
- Reconfiguration keeps the entry's connection type (local stays local) and guards its identity:
  a cloud entry is its serial, so a changed serial aborts (`wrong_charger`); a local entry that
  stores a serial is verified against the `sse` the reconnected charger reports. An entry still
  keyed by its IP (a charger that reports no serial, or one not yet migrated) moves to the
  serial when the charger reports one, else to the new address. Either way, it first checks
  that no other entry already holds that id. The identity helpers are `_is_same_charger` /
  `_reconfigured_unique_id`, and `_async_validate_charger` is the shared "connect, and tell me
  which charger answered" primitive (`_async_test_connection` wraps it for the steps that only
  need the error).
- Per-entry runtime state lives on **`entry.runtime_data`**, *not* `hass.data[DOMAIN]`. It is a
  `models.py::WattpilotRuntimeData` dataclass, and entries are typed as
  `WattpilotConfigEntry = ConfigEntry[WattpilotRuntimeData]` (quality-scale `runtime-data` /
  `strict-typing`). Fields: `charger` (the connected client), `params` (`entry.data` at setup),
  `debug_properties`, the `on_property_change` unsubscribe handle (`property_updates_unsub`),
  the connection-monitor cancel callable (`connection_monitor_cancel`), and the
  `set_goe_cloud` results (`cloud_api_key`, `cloud_api_url`). Code that needs connection settings
  outside setup (the connection gate, the update timeout) reads the entry's data directly.
- **Entry data is typed as `models.py::WattpilotEntryData`** (a `total=False` TypedDict of the six
  keys the flows store: `connection`, `friendly_name`, `ip_address`, `password`, `serial`,
  `timeout`). Home Assistant types `entry.data` as `MappingProxyType[str, Any]`, so read it through
  `models.py::entry_config(entry)`, the one place it is cast, rather than `entry.data`. Writes
  (`async_create_entry`, `async_update_entry`, `async_update_reload_and_abort`) take a `Mapping`
  and need nothing. `tests/test_configuration_schema.py` fails if a config-flow form collects a
  field the TypedDict does not declare.
  `models.py` is its own module because `utils`, `catalog` and `services` all need the type and
  `__init__` imports them. `utils.py` has `async_GetChargerFromDeviceID` /
  `async_GetDataStoreFromDeviceID` to resolve these from a HA `device_id` (used by services);
  they only consider this integration's entries.
- **Setup order:** connect → runtime data → property callback → connection monitor → forward
  platforms. Everything that is not a platform is wired up first, so a failing step only
  releases the entry's own resources (`__init__.py::_async_release_charger`, shared with
  unload) and raises `ConfigEntryError`. Setup never unloads platforms. Unload goes through
  `async_unload_platforms` and only releases the charger when every platform unloaded.
- Services are defined in `services.py`, described for the UI in `services.yaml`, and registered
  once in `__init__.py::async_setup` (not per entry): `disconnect_charger`, `reconnect_charger`, `set_goe_cloud`
  (enable/disable go-e cloud API), `set_debug_properties` (toggle property-change warning logs),
  `set_next_trip` (writes the `ftt` next-trip time as seconds since the charger's local midnight),
  `set_charging_schedule` (rewrites one of `sch_week` / `sch_satur` / `sch_sund` from the current
  object plus the supplied fields — see `schedule.py`).

### Platforms
Registered in `const.py::SUPPORTED_PLATFORMS` (a tuple): `binary_sensor`, `button`, `number`,
`select`, `sensor`, `switch`, `update`. `binary_sensor` (since #51) reuses the switch's
true/false value sets (`switch.py::TRUE_VALUES` / `FALSE_VALUES`). `diagnostics.py` provides the redacted diagnostics download. `manifest.json`
declares **no** `dependencies` — `async_forward_entry_setups` loads the platforms itself, and
that key is for integrations that must be set up before this one; do not re-add the platform
names to it.

## Quality scale

The integration targets the [HA Integration Quality Scale](https://developers.home-assistant.io/docs/core/integration-quality-scale/).
`manifest.json` declares `"quality_scale": "platinum"`, and
`custom_components/wattpilot_flex/quality_scale.yaml` tracks every rule as `done`, `exempt` (with a
reason) or `todo`. **All four tiers are met** — every one of the 54 rules is `done` or `exempt`.

Keep the file honest — it is a self-declaration, and the `manifest.json` tier must not run ahead
of it:
- When adding a feature, update the affected rule(s) in `quality_scale.yaml` in the same change.
- Only raise the `manifest.json` tier when *every* rule of that tier is `done` or `exempt`.
- `exempt` always carries a `comment` explaining why the rule cannot apply.

State of the file (as of 0.6.4): **every rule is `done` or `exempt`** — the last two, Gold's
`exception-translations` (every raise in `services.py` carries a `translation_key`, backed by the
`exceptions` section of `strings.json` / `translations/*.json` and guarded by
`tests/test_exception_translations.py`) and `reconfiguration-flow` (`async_step_reconfigure`),
landed after 0.6.4. Platinum's `async-dependency` and `strict-typing` were already done via the
`wattpilot-api` move and the strict-mypy pass; `inject-websession` is exempt because the library
speaks `websockets`, not an aiohttp/httpx session.

`manifest.json` declares **platinum**, backed by an audit rather than by the file alone: the rule
list was diffed against `script/hassfest/quality_scale.py` in `home-assistant/core@dev` (54 rules,
none missing, none invented), `brands` rests on `custom_components/wattpilot_flex/brand/`, and
`strict-typing` rests on a clean `mypy --strict` plus `py.typed` in both this package and the installed `wattpilot-api`. The two
weakest `docs-*` rules (`docs-use-cases`, `docs-examples`) and `docs-actions` were thin claims
until the README gained its **Use cases**, **Example automations** and **Actions** sections —
if you change what those sections cover, the rules go with them.

`brand/` is singular, the name Home Assistant 2026.3+ reads a custom integration's own brand images
from, in preference to the CDN. Since the domain rename it is the only copy that applies: the
`home-assistant/brands` repo holds the images only under `custom_integrations/wattpilot` and no longer
takes new custom integrations, so releases before 2026.3 show no icon for `wattpilot_flex`. That gap
is accepted; do not try to add an entry there.

The Silver `action-exceptions` rule was in direct tension with the log-and-degrade convention
below, and the trade was settled deliberately: **actions raise, everything else still logs and
degrades.** "Actions" means the service handlers in `services.py` *and* the entity action methods
(`async_turn_on` / `async_turn_off`, `async_press`, `async_select_option`,
`async_set_native_value`, `async_install`); HA's rule covers both, and entity actions were brought
in by agreement in 0.11.0. An action is invoked by a person or a script, so its failure has to
reach the UI and stop the calling automation. An entity update, a push callback or a background
poll has no such caller, so those keep logging and degrading. Do not extend the raising style
past actions without agreeing that separately.

## HACS packaging
`hacs.json` (repo root) declares the HACS metadata. `"name"` is the name HACS shows,
**Fronius Wattpilot Flex**. The integration's own name in Home Assistant is `manifest.json`'s
`"name"`, **Wattpilot Flex** (it was "Fronius Wattpilot", the same as upstream's, until 1.0.0), and its
domain is `wattpilot_flex`. `"homeassistant"` is the **minimum HA version**
and must not drift below what the code actually needs. It declares **2024.11**, set by the config
flow: `_get_reauth_entry`, `_get_reconfigure_entry` and `_abort_if_unique_id_mismatch` all arrived
in that release (`entry.runtime_data`, the previous floor, only needed 2024.6). Bump it whenever a
newer core API is adopted — and check the floor when adopting one, since nothing in the test suite
catches a too-low declaration (the 3.13 CI job tests 2026.2, not the floor itself). HACS installs from GitHub **releases**, so a version bump in
`manifest.json` only reaches users once a matching tag/release is cut.

## Common Charger Property Codes

Values are addressed by terse short-codes — the `id` of an entity in the YAML catalogs and the
identifier passed to `GetChargerProp` / `async_SetChargerProp`. The list below is the subset
actually wired up in this repo; it is **not exhaustive**. The per-platform `*.yaml` files are the
source of truth for what this integration exposes. Most are `charger.all_properties` keys; a few
sensors read Python attributes on the charger object instead (marked *attr*).

**Provenance (verified against the go-e reference):** The Wattpilot is Fronius-rebranded go-e
hardware, so many codes come from the go-e Charger API — the authoritative doc is now
[`API_KEYS_FIRMWARE/apikeys-de.md`](https://github.com/goecharger/go-eCharger-API-v2/blob/main/API_KEYS_FIRMWARE/apikeys-de.md)
(and `apikeys-en.md` / firmware-sorted variants alongside it; the old repo-root `apikeys-de.md`
path the YAML headers cite now 404s). **However, a large group of the codes this integration uses
are Fronius-specific extensions that do NOT appear anywhere in the go-e reference:** `cci`, `psm`,
`onv`, `fap`, `fam`, `ebe`, `ebo`, `ebt`, `ebv`, `pdte`, `pdt`, `fot`, `ful`, `fre`, `ftt`, `fte`,
`cae`, `cak`, `qsw`, `wcch`, `wccw` — essentially the PV-surplus, battery-boost, next-trip, and
go-e-cloud-key features. Treat the go-e doc as authoritative only for the confirmed codes; for the
Fronius-specific ones the `*.yaml` descriptions and `set_values_test.py` are the only reference.
Two further caveats: `cards` is documented by go-e but was **removed in go-e firmware 60.0** (and
is absent on Fronius firmware 43.4 — the flat `cNe`/`cNn`/`cNi` keys replace it), and
`lmo` differs — go-e documents `Default=3 / Awattar=4 / AutomaticStop=5`, while Fronius remaps it
to the Default / Eco / Next Trip modes shown in `select.yaml`.

### State / status (mostly read-only sensors)
| Code | Meaning |
|------|---------|
| `car` | Car charging state (Unknown / Idle / Charging / WaitCar / Complete / Error) |
| `carConnected` *(attr)* | Plug state (no car / charging / ready / complete) |
| `AccessState` *(attr)* | Access mode (open / locked / auto) |
| `alw` | Whether the charger allows the car to charge right now: its own verdict, combining access control, force state, schedule, price rule and (in Eco mode) PV surplus and the home-battery settings. The *Charging Permission* binary sensor. Sent only when it changes (verified on a Flex, fw 43.5), so its last report can be old while the value is current — see #50 |
| `modelStatus` | Reason charging is (dis)allowed right now — read-only |
| `nrg` | Live charging power (W); also a list of per-phase voltage/current/power values |
| `wh` | Energy charged since the car was connected (Wh) |
| `eto` | Total lifetime energy charged (Wh) |
| `err` | Internal error state (None / FiAc / FiDc / Phase / Overtemp / …) |
| `tma` | Controller temperature (°C) — a **list** of temperature sensors, not a scalar. Which indexes are populated depends on the hardware generation (older chargers 0–1; current ones 2–5, with 0–1 null — verified on a Flex, fw 43.4), so the sensor uses `value_reduce: max` rather than a fixed `value_id` |
| `loc` | Charger local time |
| `cus` / `ffb` / `lck` | Cable-unlock status / lock feedback / effective lock setting |
| `rssi`, `wst`, `ccw` | WiFi signal / WiFi status / WiFi connection info |
| `rbc`, `rbt` | Reboot counter / ms since last boot |
| `cci` | Connected solar inverter |
| `cards_0`…`cards_9` | RFID chip/card slots on firmware that still has the `cards` list — `namespacelist` sources, `value_id: energy`. The item's `cardId` is deliberately not an attribute (`tests/test_yaml_catalogs.py` guards it) |
| `c0e`…`c9e` / `c0n`…`c9n` / `c0i`…`c9i` | The same ten slots on current firmware: energy (Wh) / card name / whether an RFID id is stored. Verified on a Flex (fw 43.4), where `cards` is absent |

### Charging control (writable)
| Code | Meaning |
|------|---------|
| `frc` | Force state — the Start/Stop/Force charging buttons (Neutral / Off / On) |
| `sch_week` / `sch_satur` / `sch_sund` | The app's charging times per day type — `{control, ranges: [{begin: {hour, minute, second}, end: {…}}]}`. `control` is a **bitmask** on Fronius firmware (1 = limit charging times, 2 = PV surplus outside them; 3 observed on fw 43.4), not the Disabled/Inside/Outside enum in the client's `wattpilot.yaml`. Read by the `schedule_*` sensors, written whole by `set_charging_schedule`; the app writes only the day type being edited |
| `amp` | Max charging current per phase (A) |
| `clp` | The app's charging-current presets, a list of A values (e.g. `[10, 16, 20, 24, 32]`) — the app's slider only stops at these. Backs the `amp_preset` select via `select.yaml` `options_property`, which writes `amp` |
| `lmo` | Charging mode (Default / Eco / Next Trip) |
| `psm` | Phase switch mode (1-phase / 3-phase / auto) |
| `acs` | Access control setting |
| `ust` / `bac` | Cable unlock behaviour / button lock level |
| `ct` | Selected car profile |
| `trx` | Active transaction chip/card — 1-based over the ten slots (1 = slot 0). Read twice: as the slot number ("ID Chip Current") and, through `value_props`, as that slot's name ("ID Chip Current Name"). Also the "Authenticate" button |
| `rst` | Restart the charger (button) |
| `onv` | Newest offered firmware (`ocu` lists every offered one, `fwv` is the installed one) — drives the `update` platform. A release candidate names itself in `git describe` form: `fwv` `44.0-rc1-4-g065980e095`, `onv` `44.0-rc1-4` (a Flex on 44.0-rc1, 2026-12). PEP 440 rejects the hash, so parse firmware names with `firmware.py::parse_firmware_version`, never `Version()` directly |

### PV surplus / battery / pricing (writable config)
| Code | Meaning |
|------|---------|
| `fup` / `fap` | Enable PV-surplus charging / charge-pause toggle |
| `fst`, `fmt`, `fam` | Surplus start power (W, shown kW) / min charge time (ms, shown min) / battery threshold (%) |
| `spl3`, `mpwst`, `mptwt` | 3-phase power level (W, shown kW) / phase-switch delay / interval (ms) |
| `ebe`, `ebo`, `ebt`, `ebv` | Battery boost enable / type / discharge-until % / (raw set in test script) |
| `pdte`, `pdt`, `fot` | Discharge PV battery enable / level % / Ohmpilot temp threshold |
| `ful`, `awc`, `awp` | Lumina Strom/aWattar enable / country / max price (EUR cent) |
| `fre` | Remain in Eco mode after Next-Trip range reached |

### Next-trip charging (see `set_next_trip` service and `number.py`)
| Code | Meaning |
|------|---------|
| `ftt` | Next-trip departure time as **seconds since the charger's local midnight** (the app's 06:00 reads back as 21600). Written by `set_next_trip` as plain clock arithmetic: until 0.12.1 it was a `time.mktime` 1970 timestamp, which shifted it by the HA host's UTC offset (10 h, and negative, in Australia). CI runs in UTC and cannot see that class of bug, so `tests/test_services.py` forces the host time zone. Also in `EVENT_PROPS` |
| `fte` | Next-trip energy target (Wh, shown kWh). Setting it forces `esk: true` (kWh instead of km) |
| `esk` | Next-trip distance unit flag (workaround in `number.py::async_set_native_value`) |
| `tds` | Daylight-saving mode (3 = Australian, on the Flex). The charger applies it itself, so `set_next_trip` ignores it |

### go-e cloud API (see `set_goe_cloud` service)
| Code | Meaning |
|------|---------|
| `cae` | Cloud API enabled flag (written to toggle the go-e cloud) |
| `cak` | Cloud API key returned after enabling — read-only; a secret, so redacted in diagnostics and kept out of `EVENT_PROPS` |
| `sse` | Serial number (fallback for the charger device identifier) |

### Device metadata (used by `entities.py::device_info`)
`typ` (model), `var` (variant, `11`/`22` kW — also the `variant:` gate in YAML),
`sse` (serial), `onv` (firmware).

`const.py::EVENT_PROPS` (`ftt`) lists the properties whose changes are re-broadcast as
`wattpilot_flex_property_message` HA events. `utils.py::async_PropertyDebug` keeps an
`exclude_properties` list of noisy, high-frequency codes (e.g. `nrg`, `rssi`, `rbt`, `loc`,
`fbuf_*`, `pvopt_*`) that are suppressed from property-change debug logging.

## Conventions

- Every function body is wrapped in `try/except` that logs
  `"%s - <func>: <msg>: %s (%s.%s)"` with the entry/charger id, the exception string, and the
  exception's module/type, then returns a falsy sentinel (`False`/`None`) rather than raising.
  Match this style; failures are logged-and-degraded, not propagated.
- **Log level within that style:** a broad `except Exception` is a catch-all for something
  unexpected, so it logs with `_LOGGER.exception()` and carries a traceback. Reports of an
  expected condition — a validated-input failure outside any handler ("no id in yaml", "unknown
  device"), or a narrow handler catching a specific error — stay on `_LOGGER.error()`, since
  there is nothing to trace. `services.py::_raise_service_failure` is called *from* its handlers
  rather than being one, so it passes `exc_info=e` explicitly (ruff `LOG004` rejects a bare
  `.exception()` outside a handler).
- **Actions are the one exception** (quality-scale `action-exceptions`): `services.py` handlers and
  the entity action methods. Entity actions write through
  `entities.py::ChargerPlatformEntity._async_write_property`, which raises `entity_write_failed`
  when `async_SetChargerProp` returns `False` (that helper has already logged the cause). Anything
  unexpected goes through `_action_failure`, the entity-side twin of `_raise_service_failure`.
  They follow the same shape as the service handlers: re-raise `HomeAssistantError`, raise
  `ServiceValidationError` for a bad argument (an unknown select option, an update version the
  charger does not offer). The service handlers keep the
  same `try/except` shape and the same log line, but end in a raise — `ServiceValidationError` for
  a bad call (missing parameter, unknown device, unusable value), `HomeAssistantError` for a valid
  call the charger could not carry out. Each handler re-raises `HomeAssistantError` untouched and
  funnels anything unexpected through `_raise_service_failure`, which logs it and returns the
  wrapping error. Resolve targets via `_required` / `_async_get_charger` / `_async_get_entry_data`
  so those validation errors stay uniform. Every raise passes `translation_domain=DOMAIN` and a
  `translation_key` (plus `translation_placeholders`, values stringified) instead of a literal
  message — quality-scale `exception-translations`. A new key means adding an `exceptions` entry
  to `strings.json` **and every file in `translations/`**;
  `tests/test_exception_translations.py` (which scans every module, not just `services.py`) fails
  on a missing key, an orphaned one, or a message interpolating a placeholder the raise does not
  pass.
- Charger property short-codes (e.g. `nrg`, `acs`, `amp`, `frc`) largely come from the go-e API;
  the field reference is
  https://github.com/goecharger/go-eCharger-API-v2/blob/main/API_KEYS_FIRMWARE/apikeys-de.md
  (the YAML headers link it). Note some codes used here (`ftt`, `fte`, `cae`, `cak`, `psm`, …) are
  Fronius-specific and absent from that doc — see the property-codes section above.
- Firmware/variant/connection gating strings in YAML: firmware uses comparison prefixes
  (`>=`, `<=`, `==`, `<`, `>`) against the charger firmware version, as read by
  `firmware.py::parse_firmware_version` (so a release candidate sorts before its release:
  `44.0-rc1-4` fails `>=44.0`); `variant` is `11`/`22`;
  `connection` is `local`/`cloud`.
- User-facing strings live in `strings.json` (the English source) and `translations/`: `en.json`
  (identical to `strings.json`), `de.json`, and `fr.json` / `it.json` / `nl.json`. The last three
  were drafted in October 2026 without a native-speaker review, from the terms Fronius uses on
  its own pages in each language (*Eco Mode* and *Next Trip* stay in English, as Fronius writes
  them). Every string change has to reach all five files: `tests/test_translations.py` fails on a
  key missing from any of them. Home Assistant names an entity in the system language when it is
  created and keeps that name, so a corrected translation only renames new entities.
- **Never expose a secret or an identifying value.** Entity states, attributes and events all reach
  the recorder and every API/websocket subscriber, and `_unrecorded_attributes` only keeps a value
  out of history, not out of the live state. `const.py::REDACT_ALLPROPS` is the list of
  sensitive charger keys (it moved there from `diagnostics.py` so `utils.py` can share it).
  Logs count too, because they get pasted into issues: any log line that prints a property value
  passes it through `utils.py::loggable_value`, which masks a `REDACT_ALLPROPS` key, as
  `async_PropertyDebug` (in both `set_debug_properties` modes) and `async_SetChargerProp` do.
  `tests/test_yaml_catalogs.py` fails when a catalog entity or `EVENT_PROPS` reads one of them,
  unless the key is in `EXPOSED_REDACTED_KEYS` with a reason. Credentials (`CREDENTIALS`: `cak`,
  `wak`, `facwak`, the OCPP secrets) can never be listed there, and `FORBIDDEN_ATTRIBUTE_IDS`
  (`cardId`, `bssid`) can never be attributes. When the charger
  reports a new key, decide whether it belongs in `REDACT_ALLPROPS` before exposing it. The HACS
  review caught `cak` in `EVENT_PROPS`, `cardId` as an attribute and `cak` in the
  `set_debug_properties` warning log after all three had shipped for a long time.
