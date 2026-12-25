---
title: IdleVillage v2 Preview SSOT Map
doc_type: index
last_reviewed: 2026-12-25
source_paths: []
scope: "Documentation entry point. All repository docs are reachable from this index."
---

# IdleVillage v2 Preview SSOT Map

This directory is the v2 design preview. v2 is a fresh restart and replaces v1 gameplay rules.

變更日誌：[CHANGELOG](../CHANGELOG.md)。

## SSOT Rules

- Each gameplay rule belongs to exactly one functional module file.
- Other files may reference the owning module, but should not redefine the same formula, lifecycle, or notification rule.
- `.env.example` is the SSOT for default environment values.
- `docs/db-schema.md` is the SSOT for SQLite structure only, not gameplay logic.

## Functional Modules

| Area | SSOT file |
| :--- | :--- |
| Environment keys and global formulas | `engine/formula.md` |
| Cycle timing, triggers, refresh, burst, partial timing | `engine/cycle-engine.md` |
| Action settlement, resource shortage, output distribution | `engine/action-resolver.md` |
| Stage sequence, targets, overtime, clears | `managers/stage-manager.md` |
| Village trial: goal, timing, contribution, rewards | `managers/trial-manager.md` |
| Building XP, level cap, capped progress | `managers/building-manager.md` |
| Player state, AP, materials | [managers/player-manager.md](managers/player-manager.md) |
| Auto-tool background action streams | `managers/auto-tool-manager.md` |
| Gear upgrade rates, pity, costs | `managers/gear-manager.md` |
| Tool affix slots, extraction, bonuses | [managers/affix-manager.md](managers/affix-manager.md) |
| Automatic affix extraction change record | [changelogs/2026-09-30-auto-affix-extraction.md](changelogs/2026-09-30-auto-affix-extraction.md) |
| Affix summary display change record | [changelogs/2026-10-02-affix-summary-display.md](changelogs/2026-10-02-affix-summary-display.md) |
| Affix group display change record | [changelogs/2026-10-07-affix-group-display.md](changelogs/2026-10-07-affix-group-display.md) |
| Remove upgrade affixes change record | [changelogs/2026-10-08-remove-upgrade-affixes.md](changelogs/2026-10-08-remove-upgrade-affixes.md) |
| Trial reward equal share change record | [changelogs/2026-10-08-trial-reward-equal-share.md](changelogs/2026-10-08-trial-reward-equal-share.md) |
| Batch upgrade and auto affix change record | [changelogs/2026-10-27-batch-upgrade-and-auto-affix.md](changelogs/2026-10-27-batch-upgrade-and-auto-affix.md) |
| Remove stage clear notification change record | [changelogs/2026-11-05-remove-stage-clear-notification.md](changelogs/2026-11-05-remove-stage-clear-notification.md) |
| Remove building upgrade notification change record | [changelogs/2026-11-05-remove-building-upgrade-notification.md](changelogs/2026-11-05-remove-building-upgrade-notification.md) |
| Number thousands separator change record | [changelogs/2026-11-16-number-thousands-separator.md](changelogs/2026-11-16-number-thousands-separator.md) |
| Preserve select state change record | [changelogs/2026-11-24-preserve-select-state.md](changelogs/2026-11-24-preserve-select-state.md) |
| Streamline auto affix change record | [changelogs/2026-12-25-streamline-auto-affix.md](changelogs/2026-12-25-streamline-auto-affix.md) |
| Village resources | `managers/resource-manager.md` |
| SQLite schema | `db-schema.md` |
| Slash command routing | [discord/command-handler.md](discord/command-handler.md) |
| Embed and component rendering | [discord/ui-renderer.md](discord/ui-renderer.md) |
| Public notifications and ordering | [discord/notification.md](discord/notification.md) |
| Deployment and infrastructure | `deployment.md` |
