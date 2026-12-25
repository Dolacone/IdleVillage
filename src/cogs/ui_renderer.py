"""
ui_renderer.py — pure rendering functions for Discord embeds and components.
No database access. All data passed as plain dicts/lists.
"""

import math
from datetime import datetime, timezone

import disnake

from core.config import get_env_float, get_env_int
from core.formula import ACTION_FACILITY_BUILDING
from managers import trial_manager

ACTION_LABELS = {
    "gathering": "採集",
    "building": "建設",
    "combat": "戰鬥",
    "research": "研究",
}
ACTION_DESCRIPTIONS = {
    "gathering": "產出 🌾食物 + 🪵木頭",
    "building": "消耗 🪵木頭 | 產出 建築XP",
    "combat": "消耗 🪵木頭 | 產出 🧠知識",
    "research": "消耗 🧠知識 | 產出 研究所XP",
}
ACTION_EMOJIS = {
    "gathering": "🌾",
    "building": "🔨",
    "combat": "⚔️",
    "research": "🔬",
}
BUILDING_LABELS = {
    "gathering_field": "採集場",
    "workshop": "加工廠",
    "hunting_ground": "狩獵場",
    "research_lab": "研究所",
}
GEAR_LABELS = {
    "gathering": "採集工具",
    "building": "建設工具",
    "combat": "狩獵工具",
    "research": "研究工具",
}
STAGE_TYPE_LABELS = {
    "gathering": "採集",
    "building": "建設",
    "combat": "戰鬥",
    "research": "研究",
    "upgrade": "升級",
}
RESOURCE_LABELS = {"food": "食物", "wood": "木頭", "knowledge": "知識"}
RESOURCE_EMOJIS = {"food": "🌾", "wood": "🪵", "knowledge": "🧠"}

AFFIX_TYPE_LABELS = {
    "efficiency": "行動效率",
    "material_drop": "素材掉落",
    "upgrade_success": "強化成功",
    "upgrade_material_refund": "素材退還",
    "cycle_time_reduce": "週期縮短",
}

# Valid building targets for the action dropdown (research_lab is facility for research, not a build target)
UI_BUILDING_TARGETS = ("gathering_field", "workshop", "hunting_ground")
TRIAL_TARGETS_PER_PAGE = 25

_EXTRACT_TARGET_CODES = {
    "any": "a", "efficiency": "e", "material_drop": "m", "upgrade_success": "s",
    "upgrade_material_refund": "r", "cycle_time_reduce": "c",
}
_EXTRACT_SOURCE_CODES = {"tool": "t", "universal": "u"}
_EXTRACT_SCOPE_CODES = {"one": "o", "all": "a"}
EMPTY_EXTRACT_CODE = "----"


def encode_extract_code(
    target: str | None, value: int | None, source: str | None, scope: str | None
) -> str:
    return (
        _EXTRACT_TARGET_CODES.get(target, "-")
        + (str(value) if value in range(1, 6) else "-")
        + _EXTRACT_SOURCE_CODES.get(source, "-")
        + _EXTRACT_SCOPE_CODES.get(scope, "-")
    )


def decode_extract_code(code: str) -> tuple[str | None, int | None, str | None, str | None] | None:
    if len(code) != 4:
        return None
    tables = (
        {v: k for k, v in _EXTRACT_TARGET_CODES.items()},
        {str(n): n for n in range(1, 6)},
        {v: k for k, v in _EXTRACT_SOURCE_CODES.items()},
        {v: k for k, v in _EXTRACT_SCOPE_CODES.items()},
    )
    decoded = []
    for char, table in zip(code, tables):
        if char != "-" and char not in table:
            return None
        decoded.append(table.get(char))
    return tuple(decoded)


def fmt_num(value: int | float) -> str:
    if isinstance(value, float):
        return f"{value:,g}"
    return f"{value:,}"


def _progress_bar(progress: int, target: int, width: int = 10) -> str:
    if target <= 0:
        return "░" * width
    filled = min(width, math.floor(progress / max(target, 1) * width))
    return "█" * filled + "░" * (width - filled)


def _rate_percent(rate: float) -> int:
    return math.floor(round(rate * 100, 10))


def _unix_from_iso(iso_str: str) -> int:
    if not iso_str:
        return 0
    try:
        dt = datetime.fromisoformat(iso_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return int(dt.timestamp())
    except (ValueError, TypeError):
        return 0


def _action_display_name(action: str, action_target: str | None = None) -> str:
    if action == "building" and action_target:
        target_name = BUILDING_LABELS.get(action_target, action_target)
        return f"建設（{target_name}）"
    return ACTION_LABELS.get(action, action)


def _build_trial_line(trial_data: dict, resources: dict, now_ts: int) -> str:
    """
    Return the "🏆 試煉" status line (with a leading newline). Always shown:
    progress while active, otherwise one of openable/insufficient-resources/cooldown.
    trial_data: current trial_state row, or {} if there is no active trial.
        When inactive, it may still carry "ended_at" from the most recent
        trial, used for the cooldown check below.
    """
    if trial_data.get("is_active"):
        trial_progress = trial_data.get("progress", 0)
        trial_target = trial_data.get("target", 1)
        trial_pct = math.floor(trial_progress / max(trial_target, 1) * 100)
        trial_bar = _progress_bar(trial_progress, trial_target)
        trial_deadline_unix = _unix_from_iso(trial_data.get("started_at", "")) + get_env_int("TRIAL_DURATION_SECONDS")
        return (
            f"\n🏆 試煉 {fmt_num(trial_progress)} / {fmt_num(trial_target)} ({trial_pct}%)\n"
            f"   {trial_bar}\n"
            f"   ⏰ 期限: <t:{trial_deadline_unix}:R>\n"
        )

    trial_reopen_unix = None
    ended_at_str = trial_data.get("ended_at")
    if ended_at_str:
        cooldown = get_env_int("TRIAL_COOLDOWN_SECONDS")
        ended_unix = _unix_from_iso(ended_at_str)
        if (now_ts - ended_unix) < cooldown:
            trial_reopen_unix = ended_unix + cooldown

    if trial_reopen_unix is not None:
        return f"\n🏆 試煉 ⏳ 可於 <t:{trial_reopen_unix}:t> 後開啟\n"

    if trial_manager.get_max_trial_target(resources) > 0:
        return "\n🏆 試煉 ✅ 可開啟試煉\n"
    return "\n🏆 試煉 ⚠️ 資源不足，尚無法開啟\n"


def _trial_target_page(resources: dict, page: int) -> tuple[int, int, int, int]:
    max_target = trial_manager.get_max_trial_target(resources)
    step = get_env_int("TRIAL_TARGET_STEP")
    target_count = max_target // step if step > 0 else 0
    last_page = (target_count - 1) // TRIAL_TARGETS_PER_PAGE if target_count else 0
    clamped_page = min(max(page, 0), last_page)
    return max_target, step, target_count, clamped_page


def build_trial_target_embed(resources: dict, page: int = 0) -> disnake.Embed:
    max_target, step, target_count, clamped_page = _trial_target_page(resources, page)
    if not target_count:
        description = "目前沒有可用的試煉目標。"
    else:
        first_target = (clamped_page * TRIAL_TARGETS_PER_PAGE + 1) * step
        last_target = min((clamped_page + 1) * TRIAL_TARGETS_PER_PAGE, target_count) * step
        total_pages = (target_count - 1) // TRIAL_TARGETS_PER_PAGE + 1
        description = (
            f"選擇試煉目標（第 {clamped_page + 1}/{total_pages} 頁）\n"
            f"目標範圍：{fmt_num(first_target)} - {fmt_num(last_target)}\n"
            f"最大目標：{fmt_num(max_target)}"
        )
    return disnake.Embed(title="🏆 開啟試煉", description=description, color=disnake.Color.blue())


def build_trial_target_components(resources: dict, page: int = 0) -> list:
    _, step, target_count, clamped_page = _trial_target_page(resources, page)
    if not target_count:
        return [
            disnake.ui.ActionRow(
                disnake.ui.Button(
                    label="返回",
                    style=disnake.ButtonStyle.secondary,
                    custom_id="back_to_main",
                )
            )
        ]

    last_page = (target_count - 1) // TRIAL_TARGETS_PER_PAGE
    first_index = clamped_page * TRIAL_TARGETS_PER_PAGE + 1
    last_index = min((clamped_page + 1) * TRIAL_TARGETS_PER_PAGE, target_count)
    options = [
        disnake.SelectOption(label=fmt_num(index * step), value=str(index * step))
        for index in range(first_index, last_index + 1)
    ]
    return [
        disnake.ui.ActionRow(
            disnake.ui.StringSelect(
                custom_id="trial_target_select",
                placeholder="選擇試煉目標...",
                options=options,
            )
        ),
        disnake.ui.ActionRow(
            disnake.ui.Button(
                label="上一頁",
                style=disnake.ButtonStyle.secondary,
                custom_id=f"trial_target_page:{clamped_page - 1}",
                disabled=clamped_page == 0,
            ),
            disnake.ui.Button(
                label="下一頁",
                style=disnake.ButtonStyle.secondary,
                custom_id=f"trial_target_page:{clamped_page + 1}",
                disabled=clamped_page == last_page,
            ),
            disnake.ui.Button(
                label="返回",
                style=disnake.ButtonStyle.secondary,
                custom_id="back_to_main",
            ),
        ),
    ]


def _build_village_section(
    stage_data: dict, resources: dict, buildings: dict, action_counts: list,
    trial_data: dict | None = None,
) -> str:
    """
    Return the village status block as a text string.
    action_counts: list of (action, action_target, count) tuples.
    trial_data: current trial_state row, or None/{} if there is no active trial.
    """
    unix_ts = _unix_from_iso(stage_data.get("updated_at", ""))

    stages_cleared = stage_data.get("stages_cleared", 0)
    stage_type = stage_data.get("current_stage_type", "gathering")
    stage_name = STAGE_TYPE_LABELS.get(stage_type, stage_type)
    progress = stage_data.get("current_stage_progress", 0)
    target = stage_data.get("current_stage_target", 1)
    pct = math.floor(progress / max(target, 1) * 100)
    bar = _progress_bar(progress, target)

    stage_started_unix = _unix_from_iso(stage_data.get("stage_started_at", ""))
    overtime_secs = get_env_int("STAGE_OVERTIME_SECONDS")
    deadline_unix = stage_started_unix + overtime_secs

    now_ts = int(datetime.now(timezone.utc).timestamp())
    is_overtime = stage_started_unix > 0 and (now_ts - stage_started_unix) > overtime_secs
    overtime_line = "   ⚠️ 逾時！通關效率已降低（產出計分 ×0.5）\n" if is_overtime else ""

    trial_line = _build_trial_line(trial_data or {}, resources, now_ts)

    food = resources.get("food", 0)
    wood = resources.get("wood", 0)
    knowledge = resources.get("knowledge", 0)

    level_cap = stages_cleared // 5 + 1
    xp_per_level = get_env_int("BUILDING_XP_PER_LEVEL")
    building_lines = []
    for btype, blabel in [
        ("gathering_field", "🌾 採集場"),
        ("workshop", "🔨 加工廠"),
        ("hunting_ground", "⚔️ 狩獵場"),
        ("research_lab", "🔬 研究所"),
    ]:
        b = buildings.get(btype, {"level": 0, "xp_progress": 0})
        blevel = b.get("level", 0)
        bxp = b.get("xp_progress", 0)
        next_req = (blevel + 1) * xp_per_level
        bpct = math.floor(bxp / max(next_req, 1) * 100)
        building_lines.append(f"{blabel} Lv{fmt_num(blevel)} ({bpct}%)")

    sorted_counts = sorted(action_counts, key=lambda x: (-x[2], x[0]))
    action_lines = [_action_display_name(a, t) + f": {fmt_num(c)}" for a, t, c in sorted_counts]
    action_block = "\n".join(action_lines) if action_lines else "（無）"

    building_block = "\n".join(building_lines)
    return (
        f"(Last Update: <t:{unix_ts}:R>)\n\n"
        f"**Idle Village**\n\n"
        f"📋 關卡 {fmt_num(stages_cleared)}: {stage_name}\n"
        f"   {bar}  {fmt_num(progress)} / {fmt_num(target)} ({pct}%)\n"
        f"   ⏰ 期限: <t:{deadline_unix}:R>\n"
        f"{overtime_line}"
        f"{trial_line}"
        f"\n公用資源\n"
        f"🌾 {fmt_num(food)} | 🪵 {fmt_num(wood)} | 🧠 {fmt_num(knowledge)}\n"
        f"\n公用設施 (等級上限：Lv{fmt_num(level_cap)})\n"
        f"{building_block}\n"
        f"\n村民行動\n"
        f"```\n{action_block}\n```"
    )


def build_village_embed(
    stage_data: dict, resources: dict, buildings: dict, action_counts: list,
    trial_data: dict | None = None,
) -> disnake.Embed:
    text = _build_village_section(stage_data, resources, buildings, action_counts, trial_data)
    return disnake.Embed(description=text, color=disnake.Color.blue())


def build_main_embed(
    stage_data: dict,
    resources: dict,
    buildings: dict,
    action_counts: list,
    player_row: dict,
    trial_data: dict | None = None,
    trial_contribution: int = 0,
    trial_message: str | None = None,
) -> disnake.Embed:
    village_text = _build_village_section(stage_data, resources, buildings, action_counts, trial_data)

    gear_parts = [
        f"{ACTION_EMOJIS[a]} {fmt_num(player_row.get(f'gear_{a}', 0))}"
        for a in ("gathering", "building", "combat", "research")
    ]
    mat_parts = [
        f"{ACTION_EMOJIS[a]} {fmt_num(player_row.get(f'materials_{a}', 0))}"
        for a in ("gathering", "building", "combat", "research")
    ]
    mat_parts.append(f"🌟 {fmt_num(player_row.get('materials_universal', 0))}")
    base_output = get_env_int("BASE_OUTPUT")
    stage_bonus_per = get_env_float("STAGE_BONUS_PER_CLEAR")
    gear_bonus_per = get_env_float("GEAR_BONUS_PER_LEVEL")
    facility_bonus_per = get_env_float("FACILITY_BONUS_PER_LEVEL")
    stages_cleared = stage_data.get("stages_cleared", 0)
    upgrade_clears = stages_cleared // 5
    efficiency_parts = []
    for action_type in ("gathering", "building", "combat", "research"):
        gear_level = player_row.get(f"gear_{action_type}", 0)
        facility = ACTION_FACILITY_BUILDING[action_type]
        facility_level = buildings.get(facility, {}).get("level", 0)
        bonus = (
            upgrade_clears * stage_bonus_per
            + gear_level * gear_bonus_per
            + facility_level * facility_bonus_per
        )
        output = math.floor(base_output * (1 + bonus))
        pct = math.floor(bonus * 100)
        efficiency_parts.append(f"{ACTION_EMOJIS[action_type]} {fmt_num(output)}(+{fmt_num(pct)}%)")

    action = player_row.get("action")
    action_target = player_row.get("action_target")
    completion_time_str = player_row.get("completion_time")
    if action:
        emoji = ACTION_EMOJIS.get(action, "")
        display = _action_display_name(action, action_target)
        ct_unix = _unix_from_iso(completion_time_str or "")
        if ct_unix:
            action_line = f"🏃 行動：{emoji}{display}（下次結算：<t:{ct_unix}:R>）"
        else:
            action_line = f"🏃 行動：{emoji}{display}"
    else:
        action_line = "🏃 行動：（未設定）"

    ap = player_row.get("_ap", 0)
    ap_cap = get_env_int("AP_CAP")
    recovery_mins = get_env_int("AP_RECOVERY_MINUTES")
    ap_full_time_unix = _unix_from_iso(player_row.get("ap_full_time") or "")
    if ap < ap_cap and ap_full_time_unix:
        next_ap_unix = ap_full_time_unix - (ap_cap - ap - 1) * recovery_mins * 60
        ap_line = f"⚡ AP：{fmt_num(ap)} / {fmt_num(ap_cap)}（下次：<t:{next_ap_unix}:R>）"
    else:
        ap_line = f"⚡ AP：{fmt_num(ap)} / {fmt_num(ap_cap)}"

    trial_contrib_line = f"\n🏆 試煉貢獻：{fmt_num(trial_contribution)}" if (trial_data or {}).get("is_active") else ""
    trial_message_line = f"\n{trial_message}" if trial_message else ""

    player_section = (
        f"\n**個人資訊**\n"
        f"📊 效率：{' | '.join(efficiency_parts)}\n"
        f"🏅 工具：{' | '.join(gear_parts)}\n"
        f"🎒 素材：{' | '.join(mat_parts)}\n"
        f"{action_line}\n"
        f"{ap_line}"
        f"{trial_contrib_line}"
        f"{trial_message_line}"
    )

    return disnake.Embed(description=village_text + player_section, color=disnake.Color.blue())


def build_main_components(
    player_row: dict,
    buildings: dict,
    *,
    pending_action: str | None = None,
    pending_target: str | None = None,
    trial_data: dict | None = None,
    resources: dict | None = None,
    active_auto_tools: set | list | None = None,
) -> list:
    ap = player_row.get("_ap", 0)
    trial_data = trial_data or {}
    can_start_trial = not trial_data.get("is_active")
    if can_start_trial:
        ended_at_str = trial_data.get("ended_at")
        if ended_at_str:
            cooldown = get_env_int("TRIAL_COOLDOWN_SECONDS")
            ended_unix = _unix_from_iso(ended_at_str)
            now_unix = int(datetime.now(timezone.utc).timestamp())
            can_start_trial = (now_unix - ended_unix) >= cooldown
    if can_start_trial:
        resources = resources or {}
        can_start_trial = trial_manager.get_max_trial_target(resources) > 0

    # A tool running as an auto-tool cannot also be selected as the manual action.
    active_auto = set(active_auto_tools or [])
    selectable_actions = [a for a in ("gathering", "building", "combat", "research") if a not in active_auto]
    if selectable_actions:
        action_options = [
            disnake.SelectOption(
                label=f"{ACTION_EMOJIS[a]} {ACTION_LABELS[a]}",
                value=a,
                description=ACTION_DESCRIPTIONS[a],
                default=(pending_action == a),
            )
            for a in selectable_actions
        ]
        action_select_disabled = False
    else:
        action_options = [disnake.SelectOption(label="（所有工具皆為自動工具）", value="none")]
        action_select_disabled = True

    rows = [
        disnake.ui.ActionRow(
            disnake.ui.Button(
                label="⚡ 消耗AP立刻完成三次行動",
                style=disnake.ButtonStyle.primary,
                custom_id="burst_execute",
                disabled=(ap < 1 or player_row.get("action") is None),
            ),
            disnake.ui.Button(
                label="🔨 強化工具",
                style=disnake.ButtonStyle.primary,
                custom_id="open_gear_upgrade",
            ),
            disnake.ui.Button(
                label="🏆 開啟試煉",
                style=disnake.ButtonStyle.primary,
                custom_id="open_trial_start",
                disabled=not can_start_trial,
            ),
            disnake.ui.Button(
                label="⚙️ 自動工具",
                style=disnake.ButtonStyle.primary,
                custom_id="open_auto_tool",
            ),
        ),
        disnake.ui.ActionRow(
            disnake.ui.StringSelect(
                custom_id="action_select",
                placeholder="選擇行動...",
                options=action_options,
                disabled=action_select_disabled,
            )
        ),
    ]

    if pending_action == "building":
        xp_per_level = get_env_int("BUILDING_XP_PER_LEVEL")
        target_options = []
        for btype in UI_BUILDING_TARGETS:
            b = buildings.get(btype, {"level": 0, "xp_progress": 0})
            blevel = b.get("level", 0)
            bxp = b.get("xp_progress", 0)
            next_req = (blevel + 1) * xp_per_level
            target_options.append(
                disnake.SelectOption(
                    label=f"{BUILDING_LABELS[btype]} Lv{fmt_num(blevel)}",
                    value=btype,
                    description=f"XP: {fmt_num(bxp)}/{fmt_num(next_req)}",
                    default=(pending_target == btype),
                )
            )
        rows.append(
            disnake.ui.ActionRow(
                disnake.ui.StringSelect(
                    custom_id="building_target_select",
                    placeholder="選擇建設目標...",
                    options=target_options,
                )
            )
        )

    confirm_enabled = pending_action is not None and (
        pending_action != "building" or pending_target is not None
    )
    if pending_action == "building" and pending_target:
        confirm_id = f"confirm_action:building:{pending_target}"
    elif pending_action and pending_action != "building":
        confirm_id = f"confirm_action:{pending_action}"
    else:
        confirm_id = "confirm_action:none"

    rows.append(
        disnake.ui.ActionRow(
            disnake.ui.Button(
                label="✅ 確認行動",
                style=disnake.ButtonStyle.success,
                custom_id=confirm_id,
                disabled=not confirm_enabled,
            )
        )
    )

    return rows


def _build_affix_summary(affixes: list) -> list[str]:
    totals = {affix_type: 0 for affix_type in AFFIX_TYPE_LABELS}
    for affix in affixes:
        affix_type = affix["affix_type"]
        if affix_type in totals:
            totals[affix_type] += affix["value"]
    lines = [
        f"{label}: {fmt_num(totals[affix_type])}%"
        for affix_type, label in AFFIX_TYPE_LABELS.items()
        if totals[affix_type] > 0
    ]
    return lines or ["（尚無詞條）"]


_MAX_SELECT_OPTIONS = 25
_AFFIX_TYPE_ORDER = {t: i for i, t in enumerate(AFFIX_TYPE_LABELS)}


def _group_affixes(affixes: list) -> list[tuple[str, int, int]]:
    """Return (affix_type, value, count) sorted by type order, then value descending."""
    counts: dict[tuple[str, int], int] = {}
    for a in affixes:
        key = (a["affix_type"], a["value"])
        counts[key] = counts.get(key, 0) + 1
    keys = sorted(counts, key=lambda k: (_AFFIX_TYPE_ORDER.get(k[0], len(_AFFIX_TYPE_ORDER)), -k[1]))
    return [(t, v, counts[(t, v)]) for t, v in keys]


def _affix_group_label(affix_type: str, value: int) -> str:
    return f"{AFFIX_TYPE_LABELS.get(affix_type, affix_type)}（+{fmt_num(value)}%）"


def _build_affix_section(affixes: list, max_slots: int) -> str:
    """Return grouped affix text block, or empty string when no slots unlocked."""
    if max_slots == 0:
        return ""
    lines = ["─────────────────────────────", f"詞條槽（{fmt_num(len(affixes))}/{fmt_num(max_slots)}）"]
    for affix_type, value, count in _group_affixes(affixes):
        lines.append(f"{_affix_group_label(affix_type, value)} x {fmt_num(count)}")
    empty = max_slots - len(affixes)
    if empty > 0:
        lines.append(f"空槽 x {fmt_num(empty)}")
    return "\n" + "\n".join(lines)


def _extract_setting_line(ax: str) -> str:
    target, value, source, scope = decode_extract_code(ax) or (None,) * 4
    if None in (target, value, source, scope):
        return "抽取設定：未設定"
    effect = "任意" if target == "any" else AFFIX_TYPE_LABELS[target]
    value_label = str(value) if value == 5 else f"{value}+"
    source_label = {"tool": "工具素材", "universal": "萬能素材"}[source]
    scope_label = {"one": "僅一格", "all": "所有空格"}[scope]
    return f"抽取設定：{effect} {value_label} ｜ {source_label} ｜ {scope_label}"


def build_gear_embed(
    upgrade_info: dict,
    gear_type: str | None,
    result: dict | None = None,
    *,
    affixes: list | None = None,
    max_slots: int = 0,
    ax: str = EMPTY_EXTRACT_CODE,
    extract_result: dict | None = None,
) -> disnake.Embed:
    if gear_type is None:
        return disnake.Embed(description="🔨 工具強化\n請選擇工具類型與強化模式", color=disnake.Color.blue())
    label = GEAR_LABELS.get(gear_type, gear_type)
    emoji = ACTION_EMOJIS.get(gear_type, "")
    mat_label = f"{emoji} {ACTION_LABELS.get(gear_type, gear_type)} 素材"

    gear_level = upgrade_info.get("gear_level", 0)
    target_level = upgrade_info.get("target_level", gear_level + 1)
    rate = upgrade_info.get("rate", 0.0)
    pity = upgrade_info.get("pity", 0)
    material_cost = upgrade_info.get("material_cost", target_level)
    gear_cap = upgrade_info.get("gear_cap", 0)
    ap = upgrade_info.get("ap", 0)
    materials = upgrade_info.get("materials", 0)
    universal_materials = upgrade_info.get("universal_materials", 0)
    ap_cap = get_env_int("AP_CAP")

    pity_bonus_per = get_env_float("GEAR_PITY_BONUS")
    base_rate = max(
        get_env_float("GEAR_MIN_SUCCESS_RATE"),
        1.0 - gear_level * get_env_float("GEAR_RATE_LOSS_PER_LEVEL"),
    )
    final_rate = min(1.0, base_rate + pity * pity_bonus_per)
    base_rate_pct = _rate_percent(base_rate)
    final_rate_pct = _rate_percent(final_rate)
    pity_display = _rate_percent(pity_bonus_per)

    mode = upgrade_info.get("mode", "normal")
    mode_labels = {"normal": "標準", "buffer": "墊檔", "risky": "鐵齒"}
    mode_label = mode_labels.get(mode, mode)

    risky_failed_levels = upgrade_info.get("risky_failed_levels", 0)
    risky_bonus_pct = upgrade_info.get("risky_bonus_pct", 0.0)

    # For normal/risky mode, use the actual rate from upgrade_info which includes the risky bonus
    if mode in ("normal", "risky") and rate > final_rate:
        final_rate_pct = _rate_percent(min(1.0, rate))

    pity_total_pct = fmt_num(pity * pity_display)
    risky_bonus_display = fmt_num(risky_bonus_pct)

    if mode == "buffer":
        rate_line = "成功率：0%（墊檔不進行強化）"
    else:
        rate_line = f"成功率：{base_rate_pct}%（+保底{pity_total_pct}% +鐵齒{risky_bonus_display}%）= {final_rate_pct}%"

    lines = [
        "🔨 工具強化",
        "─────────────────────────────",
        f"{label}：Lv{fmt_num(gear_level)} → Lv{fmt_num(target_level)}",
        f"模式：{mode_label}",
        rate_line,
    ]

    if mode in ("normal", "risky"):
        lines.extend([
            f"保底率：{fmt_num(pity)} x {fmt_num(pity_display)}% = {pity_total_pct}%",
            f"鐵齒率：{fmt_num(risky_failed_levels)} x 0.01% = {risky_bonus_display}%",
        ])

    lines.extend([
        f"消耗：⚡ 1 AP + {fmt_num(material_cost)} 個 {mat_label}",
        f"持有素材：{fmt_num(materials)} 個 ｜ 🌟 萬能素材：{fmt_num(universal_materials)} 個",
        f"⚡ AP：{fmt_num(ap)} / {fmt_num(ap_cap)}",
        f"工具等級上限：Lv{fmt_num(gear_cap)}（研究所 Lv{fmt_num(gear_cap)}）",
    ])

    if max_slots > 0:
        current_affixes = affixes or []
        lines.append(
            "\n─────────────────────────────\n"
            f"詞條槽（{fmt_num(len(current_affixes))}/{fmt_num(max_slots)}）\n"
            + "\n".join(_build_affix_summary(current_affixes))
        )

    lines.append("\n" + _extract_setting_line(ax))

    if result is not None:
        if result.get("type") == "sacrifice":
            n = result.get("sacrificed", 0)
            lines.append(f"\n🩸 獻祭完成！消耗 {fmt_num(n)} 個 {mat_label}，鐵齒加成 +{fmt_num(round(n * 0.01, 2))}%")
        elif result.get("error"):
            lines.append(f"\n⚠️ 操作失敗：{result['error']}")
        else:
            result_mode = result.get("mode", "normal")
            if result.get("success"):
                lines.append(f"\n✅ 強化成功！{label} 升至 Lv{fmt_num(result.get('new_level', target_level))}")
            elif result_mode == "buffer":
                lines.append(f"\n🛡️ 墊檔完成。保底計數 +1（現為 {fmt_num(result.get('pity_after', pity + 1))}）")
            elif result_mode == "risky":
                lines.append(f"\n💀 鐵齒失敗！等級與保底計數歸零")
            else:
                lines.append(f"\n❌ 強化失敗。保底計數 +1")

    if extract_result is not None:
        extract_texts = {
            "filled": f"✨ 抽到 {fmt_num(extract_result.get('n', 0))} 個詞條",
            "not_capped": "✨ 尚未強化到頂，未抽取",
            "no_slot": "✨ 沒有空槽，未抽取",
            "error": "⚠️ 抽取失敗，素材與詞條未變更。",
        }
        lines.append(("" if result is not None else "\n") + extract_texts[extract_result["status"]])

    color = disnake.Color.green() if (result and result.get("success")) else disnake.Color.blue()
    return disnake.Embed(description="\n".join(lines), color=color)


_UPGRADE_MODE_DEFS = (
    ("標準", "normal", "正常強化：消耗全額素材，成功升級，失敗保底+1"),
    ("墊檔", "buffer", "消耗一半素材，直接獲得一個保底計數，不進行強化"),
    ("鐵齒", "risky", "僅消耗 1 個素材，成功 +1~+3（50/35/15%），失敗則工具等級與 pity 均歸零"),
)

_UPGRADE_COUNT_DEFS = (("1 次", "1"), ("5 次", "5"), ("10 次", "10"), ("20 次", "20"), ("無限", "inf"))


def build_gear_components(
    gear_type: str | None,
    mode: str | None,
    can_attempt: bool,
    player_gear: dict,
    gear_cap: int,
    *,
    affixes: list | None = None,
    max_slots: int = 0,
    materials: int = 0,
    count: str | None = None,
    ax: str = EMPTY_EXTRACT_CODE,
    universal_materials: int = 0,
) -> list:
    bonus_pct = math.floor(get_env_float("GEAR_BONUS_PER_LEVEL") * 100)

    def gear_description(g: str) -> str:
        current = player_gear.get(g, 0)
        if current >= gear_cap:
            return f"已達等級上限 Lv{fmt_num(gear_cap)}"
        current_total = current * bonus_pct
        next_total = (current + 1) * bonus_pct
        return (
            f"Lv{fmt_num(current)} → Lv{fmt_num(current + 1)}: "
            f"{ACTION_LABELS[g]}產出 +{fmt_num(current_total)}% → +{fmt_num(next_total)}%"
        )

    gear_options = [
        disnake.SelectOption(
            label=f"{ACTION_EMOJIS[g]} {GEAR_LABELS[g]}",
            value=g,
            description=gear_description(g),
            default=(gear_type == g),
        )
        for g in ("gathering", "building", "combat", "research")
    ]

    mode_options = [
        disnake.SelectOption(label=label, value=value, description=desc, default=(value == mode))
        for label, value, desc in _UPGRADE_MODE_DEFS
    ]

    count_options = [
        disnake.SelectOption(label=label, value=value, default=(value == count))
        for label, value in _UPGRADE_COUNT_DEFS
    ]

    _gt = gear_type or "none"
    _m = mode or "none"
    _c = count or "none"
    occupied_slots = {a.get("slot_index") for a in (affixes or []) if 0 <= a.get("slot_index", -1) < max_slots}
    has_empty_slot = any(slot not in occupied_slots for slot in range(max_slots))
    extract_state = decode_extract_code(ax)
    if gear_type is None or extract_state is None or None in extract_state:
        combo_disabled = True
    elif player_gear.get(gear_type, 0) < gear_cap:
        combo_disabled = not can_attempt or mode is None or count is None
    else:
        source_enough = materials >= 1 if extract_state[2] == "tool" else universal_materials >= 5
        combo_disabled = not has_empty_slot or not source_enough

    rows = [
        disnake.ui.ActionRow(
            disnake.ui.StringSelect(
                custom_id=f"gear_type_select:{_m}:{_c}:{ax}",
                placeholder="選擇工具類型...",
                options=gear_options,
            )
        ),
        disnake.ui.ActionRow(
            disnake.ui.StringSelect(
                custom_id=f"upgrade_mode_select:{_gt}:{_c}:{ax}",
                placeholder="選擇強化模式...",
                options=mode_options,
            )
        ),
        disnake.ui.ActionRow(
            disnake.ui.StringSelect(
                custom_id=f"upgrade_count_select:{_gt}:{_m}:{ax}",
                placeholder="選擇執行次數...",
                options=count_options,
            )
        ),
        disnake.ui.ActionRow(
            disnake.ui.Button(
                label="🎲 強化工具",
                style=disnake.ButtonStyle.success,
                custom_id=f"attempt_upgrade:{_gt}:{_m}:{_c}:{ax}",
                disabled=not can_attempt or mode is None or count is None,
            ),
            disnake.ui.Button(
                label="✨ 自動抽取",
                style=disnake.ButtonStyle.success,
                custom_id=f"open_auto_affix:{_gt}:{_m}:{_c}:{ax}",
                disabled=not has_empty_slot,
            ),
            disnake.ui.Button(
                label="🔁 強化+抽取",
                style=disnake.ButtonStyle.success,
                custom_id=f"upgrade_and_extract:{_gt}:{_m}:{_c}:{ax}",
                disabled=combo_disabled,
            ),
        ),
        disnake.ui.ActionRow(
            disnake.ui.Button(
                label="🔮 詞條管理",
                style=disnake.ButtonStyle.primary,
                custom_id=f"open_affix_mgmt:{_gt}:{_m}:{_c}:{ax}",
                disabled=(max_slots == 0),
            ),
            disnake.ui.Button(
                label="🩸 獻祭素材",
                style=disnake.ButtonStyle.danger,
                custom_id=f"sacrifice_material:{_gt}:{_m}:{_c}:{ax}",
                disabled=(materials == 0),
            ),
            disnake.ui.Button(
                label="← 返回",
                style=disnake.ButtonStyle.secondary,
                custom_id="back_to_main",
            ),
        ),
    ]

    return rows


def build_affix_embed(
    gear_type: str | None,
    player_gear: dict,
    affixes: list,
    max_slots: int,
    selected_group: tuple[str, int] | None = None,
    materials: int = 0,
    universal_materials: int = 0,
) -> disnake.Embed:
    if gear_type is None:
        return disnake.Embed(description="🔮 詞條管理\n請選擇工具類型", color=disnake.Color.purple())
    label = GEAR_LABELS.get(gear_type, gear_type)
    lines = [
        f"🔮 詞條管理 — {ACTION_EMOJIS.get(gear_type, '')} {label}",
        f"持有素材：{fmt_num(materials)} 個 ｜ 🌟 萬能素材：{fmt_num(universal_materials)} 個",
    ]
    affix_section = _build_affix_section(affixes, max_slots)
    if affix_section:
        lines.append("\n詞條合計\n" + "\n".join(_build_affix_summary(affixes)))
        lines.append(affix_section)
    if selected_group is not None and any(
        (a["affix_type"], a["value"]) == tuple(selected_group) for a in affixes
    ):
        lines.append(f"\n即將清除：{_affix_group_label(*selected_group)}")
    embed = disnake.Embed(description="\n".join(lines), color=disnake.Color.purple())
    return embed


def build_affix_components(
    gear_type: str | None,
    player_gear: dict,
    gear_cap: int,
    affixes: list,
    max_slots: int,
    selected_group: tuple[str, int] | None = None,
    mode: str | None = None,
    count: str | None = None,
    ax: str = EMPTY_EXTRACT_CODE,
) -> list:
    bonus_pct = math.floor(get_env_float("GEAR_BONUS_PER_LEVEL") * 100)

    def gear_description(g: str) -> str:
        current = player_gear.get(g, 0)
        if current >= gear_cap:
            return f"已達等級上限 Lv{fmt_num(gear_cap)}"
        current_total = current * bonus_pct
        next_total = (current + 1) * bonus_pct
        return (
            f"Lv{fmt_num(current)} → Lv{fmt_num(current + 1)}: "
            f"{ACTION_LABELS[g]}產出 +{fmt_num(current_total)}% → +{fmt_num(next_total)}%"
        )

    gear_options = [
        disnake.SelectOption(
            label=f"{ACTION_EMOJIS[g]} {GEAR_LABELS[g]}",
            value=g,
            description=gear_description(g),
            default=(gear_type == g),
        )
        for g in ("gathering", "building", "combat", "research")
    ]

    _gt = gear_type or "none"
    _mca = f"{mode or 'none'}:{count or 'none'}:{ax}"

    rows = [
        disnake.ui.ActionRow(
            disnake.ui.StringSelect(
                custom_id=f"affix_gear_select:{_mca}",
                placeholder="選擇工具類型...",
                options=gear_options,
            )
        ),
    ]

    if affixes:
        groups = _group_affixes(affixes)
        hidden = max(0, len(groups) - _MAX_SELECT_OPTIONS)
        if hidden:
            kept = sorted(
                groups, key=lambda g: (g[1], _AFFIX_TYPE_ORDER.get(g[0], len(_AFFIX_TYPE_ORDER)))
            )[:_MAX_SELECT_OPTIONS]
            groups = [g for g in groups if g in kept]
        placeholder = "選擇要清除的詞條..." + (f"（另有 {hidden} 組未列出）" if hidden else "")
        affix_options = [
            disnake.SelectOption(
                label=f"{_affix_group_label(t, v)} x {c}",
                value=f"{t}:{v}",
                default=(selected_group is not None and tuple(selected_group) == (t, v)),
            )
            for t, v, c in groups
        ]
        rows.append(
            disnake.ui.ActionRow(
                disnake.ui.StringSelect(
                    custom_id=f"affix_slot_select:{_gt}:{_mca}",
                    placeholder=placeholder,
                    options=affix_options,
                )
            )
        )

    rows.append(
        disnake.ui.ActionRow(
            disnake.ui.Button(
                label="🗑️ 清除詞條",
                style=disnake.ButtonStyle.danger,
                custom_id=(
                    f"affix_clear:{_gt}:{selected_group[0]}:{selected_group[1]}:{_mca}"
                    if selected_group is not None else f"affix_clear:{_gt}:none:none:{_mca}"
                ),
                disabled=(selected_group is None),
            ),
            disnake.ui.Button(
                label="← 返回",
                style=disnake.ButtonStyle.secondary,
                custom_id=f"back_to_gear:{_gt}:{_mca}",
            ),
        )
    )

    return rows


def build_auto_affix_embed(
    gear_type: str | None,
    materials: int,
    universal_materials: int,
    max_slots: int,
    affixes: list,
    target_affix_type: str | None = None,
    min_value: int | None = None,
    material_source: str | None = None,
    error: str | None = None,
    scope: str | None = None,
) -> disnake.Embed:
    label = GEAR_LABELS.get(gear_type, gear_type or "")
    lines = [f"✨ 自動抽取 — {label}", f"持有素材：{fmt_num(materials)} 個 ｜ 🌟 萬能素材：{fmt_num(universal_materials)} 個"]
    lines.append(f"詞條槽（{fmt_num(len(affixes))}/{fmt_num(max_slots)}）")
    if error:
        lines.append(error)
    effect = "任意" if target_affix_type == "any" else AFFIX_TYPE_LABELS.get(target_affix_type, "未選擇")
    lines.append(f"目標效果：{effect}")
    value_label = str(min_value) if min_value == 5 else f"{min_value}+" if min_value is not None else "未選擇"
    lines.append(f"目標數值：{value_label}")
    source = {"tool": "工具素材", "universal": "萬能素材"}.get(material_source, "未選擇")
    lines.append(f"花費素材：{source}")
    scope_label = {"one": "僅一格", "all": "所有空格"}.get(scope, "未選擇")
    lines.append(f"抽取數量：{scope_label}")
    lines.append("每次抽選：1 工具素材或 5 萬能素材")
    return disnake.Embed(description="\n".join(lines), color=disnake.Color.purple())


def build_auto_affix_components(
    gear_type: str | None,
    materials: int,
    universal_materials: int,
    max_slots: int,
    affixes: list,
    target_affix_type: str | None = None,
    min_value: int | None = None,
    material_source: str | None = None,
    error: str | None = None,
    confirmation_token: str | None = None,
    scope: str | None = None,
    mode: str | None = None,
    count: str | None = None,
) -> list:
    gear = gear_type or "none"
    target = target_affix_type or "none"
    value = str(min_value) if min_value is not None else "none"
    source = material_source or "none"
    scope_value = scope or "none"
    mode_count = f"{mode or 'none'}:{count or 'none'}"

    def state_id(prefix: str) -> str:
        return f"{prefix}:{gear}:{target}:{value}:{source}:{scope_value}"

    def state_id_mc(prefix: str) -> str:
        return f"{state_id(prefix)}:{mode_count}"

    rows = [disnake.ui.ActionRow(disnake.ui.StringSelect(
        custom_id=state_id_mc("auto_affix_target"), placeholder="選擇目標效果...",
        options=[
            disnake.SelectOption(label="任意", value="any", default=target_affix_type == "any"),
            *[disnake.SelectOption(label=AFFIX_TYPE_LABELS[t], value=t, default=target_affix_type == t)
              for t in AFFIX_TYPE_LABELS],
        ],
    ))]
    rows.append(disnake.ui.ActionRow(disnake.ui.StringSelect(
        custom_id=state_id_mc("auto_affix_value"), placeholder="選擇目標數值...",
        options=[disnake.SelectOption(label=(str(n) if n == 5 else f"{n}+"), value=str(n), default=min_value == n) for n in range(1, 6)],
    )))
    rows.append(disnake.ui.ActionRow(disnake.ui.StringSelect(
        custom_id=state_id_mc("auto_affix_material"), placeholder="選擇花費素材...",
        options=[
            disnake.SelectOption(label="工具素材", value="tool", default=material_source == "tool"),
            disnake.SelectOption(label="萬能素材", value="universal", default=material_source == "universal"),
        ],
    )))
    rows.append(disnake.ui.ActionRow(disnake.ui.StringSelect(
        custom_id=state_id_mc("auto_affix_scope"), placeholder="選擇抽取數量...",
        options=[
            disnake.SelectOption(label="僅一格", value="one", default=scope == "one"),
            disnake.SelectOption(label="所有空格", value="all", default=scope == "all"),
        ],
    )))
    complete = (
        (target_affix_type == "any" or target_affix_type in AFFIX_TYPE_LABELS)
        and min_value in range(1, 6) and material_source in ("tool", "universal")
        and scope in ("one", "all")
    )
    occupied_slots = {a.get("slot_index") for a in affixes if 0 <= a.get("slot_index", -1) < max_slots}
    expected_slot = next((slot for slot in range(max_slots) if slot not in occupied_slots), None)
    has_empty_slot = expected_slot is not None
    valid_gear = gear_type in GEAR_LABELS
    enough_material = (materials >= 1 if material_source == "tool" else universal_materials >= 5)
    valid_token = (
        isinstance(confirmation_token, str) and len(confirmation_token) == 8
        and all(character.isascii() and (character.isalnum() or character in "-_") for character in confirmation_token)
    )
    confirm_id = f"{state_id('auto_affix_run')}:{expected_slot if expected_slot is not None else 'none'}:{confirmation_token or 'none'}:{mode_count}"
    rows.append(disnake.ui.ActionRow(
        disnake.ui.Button(label="✅ 開始自動抽取", style=disnake.ButtonStyle.success,
                          custom_id=confirm_id, disabled=not (valid_gear and complete and has_empty_slot and enough_material and valid_token)),
        disnake.ui.Button(label="← 返回工具強化", style=disnake.ButtonStyle.secondary,
                          custom_id=f"back_to_gear:{gear}:{mode_count}:{encode_extract_code(target_affix_type, min_value, material_source, scope)}"),
    ))
    return rows


_AUTO_TOOL_ORDER = ("gathering", "building", "combat", "research")


def build_auto_tool_embed(
    active_rows: list, max_hours: int, materials: dict | None = None, error: str | None = None
) -> disnake.Embed:
    """Auto-tool sub-interface embed: running tools with remaining time and material runway."""
    materials = materials or {}
    lines = ["⚙️ 自動工具", "─────────────────────────────"]
    if error:
        lines.append(error)
        lines.append("─────────────────────────────")
    if active_rows:
        lines.append("運行中：")
        for row in active_rows:
            tt = row["tool_type"]
            label = f"{ACTION_EMOJIS.get(tt, '')} {GEAR_LABELS.get(tt, tt)}"
            deadline = _unix_from_iso(row["expires_at"])
            line = f"{label} — 到期 <t:{deadline}:R>"
            if tt == "building" and row.get("action_target"):
                line += f"（{BUILDING_LABELS.get(row['action_target'], row['action_target'])}）"
            line += f"｜素材可撐 {fmt_num(materials.get(tt, 0))} 小時"
            lines.append(line)
    else:
        lines.append("目前沒有運行中的自動工具。")
    lines.append("─────────────────────────────")
    lines.append(
        f"啟動時選運行時數（上限 {max_hours} 小時），每小時開始扣 1 個該工具素材；"
        f"素材用完即自動停止。運行中可隨時加時間（不超過上限）或減時間（減到底即停止）。"
    )
    return disnake.Embed(description="\n".join(lines), color=disnake.Color.teal())


def build_auto_tool_components(
    idle_tools: list,
    active_rows: list,
    *,
    selected_tool: str | None = None,
    selected_target: str | None = None,
    selected_delta: int | None = None,
    max_add: int = 0,
    max_subtract: int = 0,
) -> list:
    """
    Auto-tool sub-interface components.

    idle_tools: tool types that can be started (not manual action, not running).
    active_rows: running auto-tool rows (selectable for time adjustment).
    An idle tool shows one "initial hours" select (+1..+max_add); a running tool shows an
    add-time select (+1..+max_add) and a subtract-time select (-1..-max_subtract, bottom step
    stops it). The chosen signed hours is `selected_delta`, carried on the confirm custom_id.
    """
    active_types = [r["tool_type"] for r in active_rows]
    selectable = [t for t in _AUTO_TOOL_ORDER if t in idle_tools or t in active_types]
    is_running = selected_tool in active_types
    delta_suffix = "none" if selected_delta is None else selected_delta

    if selectable:
        tool_options = [
            disnake.SelectOption(
                label=f"{ACTION_EMOJIS.get(t, '')} {GEAR_LABELS.get(t, t)}",
                value=t,
                description=("運行中（調整時間）" if t in active_types else "啟動"),
                default=(selected_tool == t),
            )
            for t in selectable
        ]
        tool_disabled = False
    else:
        tool_options = [disnake.SelectOption(label="（沒有可用的工具）", value="none")]
        tool_disabled = True

    rows = [
        disnake.ui.ActionRow(
            disnake.ui.StringSelect(
                custom_id=f"auto_tool_type_select:{delta_suffix}",
                placeholder="選擇工具...",
                options=tool_options,
                disabled=tool_disabled,
            )
        )
    ]

    # Build target only when STARTING a building auto-tool (a running one's target is fixed).
    if selected_tool == "building" and not is_running:
        target_options = [
            disnake.SelectOption(
                label=BUILDING_LABELS[b], value=b, default=(selected_target == b)
            )
            for b in UI_BUILDING_TARGETS
        ]
        rows.append(
            disnake.ui.ActionRow(
                disnake.ui.StringSelect(
                    custom_id=f"auto_tool_target_select:{selected_tool}:{delta_suffix}",
                    placeholder="選擇建設目標...",
                    options=target_options,
                )
            )
        )

    def _hours_select(custom_id, placeholder, values, empty_label):
        if values:
            options = [
                disnake.SelectOption(label=lbl, value=str(v), default=(selected_delta == v))
                for v, lbl in values
            ]
            disabled = False
        else:
            options = [disnake.SelectOption(label=empty_label, value="none")]
            disabled = True
        return disnake.ui.ActionRow(
            disnake.ui.StringSelect(
                custom_id=custom_id, placeholder=placeholder, options=options, disabled=disabled
            )
        )

    if selected_tool is not None:
        target_suffix = selected_target or "none"
        if is_running:
            add_values = [(n, f"+{n} 小時") for n in range(1, max_add + 1)]
            rows.append(_hours_select(
                f"auto_tool_add_select:{selected_tool}:{target_suffix}",
                "加時間...", add_values, "（已達上限）",
            ))
            sub_values = [
                (-n, ("停止（清空剩餘時間）" if n == max_subtract else f"-{n} 小時"))
                for n in range(1, max_subtract + 1)
            ]
            rows.append(_hours_select(
                f"auto_tool_sub_select:{selected_tool}:{target_suffix}",
                "減時間...", sub_values, "（無法減少）",
            ))
        else:
            start_values = [(n, f"{n} 小時") for n in range(1, max_add + 1)]
            rows.append(_hours_select(
                f"auto_tool_add_select:{selected_tool}:{target_suffix}",
                "選擇初始運行時數...", start_values, "（無法啟動）",
            ))

    if is_running:
        ready = selected_delta is not None and (
            (selected_delta > 0 and selected_delta <= max_add)
            or (selected_delta < 0 and -selected_delta <= max_subtract)
        )
    else:
        ready = (
            selected_tool is not None
            and selected_delta is not None
            and 1 <= selected_delta <= max_add
            and (selected_tool != "building" or selected_target is not None)
        )
    confirm_id = (
        f"auto_tool_confirm:{selected_tool}:{selected_delta}:{selected_target or 'none'}"
        if ready
        else "auto_tool_confirm:none"
    )
    rows.append(
        disnake.ui.ActionRow(
            disnake.ui.Button(
                label="✅ 確認",
                style=disnake.ButtonStyle.success,
                custom_id=confirm_id,
                disabled=not ready,
            ),
            disnake.ui.Button(
                label="← 返回",
                style=disnake.ButtonStyle.secondary,
                custom_id="back_to_main",
            ),
        )
    )
    return rows


def build_manager_embed(target_user_display_name: str, player_data: dict) -> disnake.Embed:
    embed = disnake.Embed(
        title=f"玩家管理：{target_user_display_name}",
        color=disnake.Color.orange(),
    )

    for prefix, field_name in (
        ("gear", "工具等級"),
        ("materials", "素材數量"),
        ("pity", "保底計數"),
    ):
        value = " ｜ ".join(
            f"{ACTION_LABELS[a]} {fmt_num(player_data.get(f'{prefix}_{a}', 0))}"
            for a in ("gathering", "building", "combat", "research")
        )
        if prefix == "materials":
            value += f" ｜ 萬能 {fmt_num(player_data.get('materials_universal', 0))}"
        embed.add_field(name=field_name, value=value, inline=False)

    embed.add_field(
        name="鐵齒失敗累積",
        value=fmt_num(player_data.get("risky_failed_levels", 0)),
        inline=False,
    )

    return embed


def build_manager_components(target_user_id: str) -> list:
    return [
        disnake.ui.ActionRow(
            disnake.ui.Button(
                label="編輯工具等級",
                style=disnake.ButtonStyle.secondary,
                custom_id=f"mgr_edit_gear:{target_user_id}",
            ),
            disnake.ui.Button(
                label="編輯素材",
                style=disnake.ButtonStyle.secondary,
                custom_id=f"mgr_edit_material:{target_user_id}",
            ),
            disnake.ui.Button(
                label="編輯保底",
                style=disnake.ButtonStyle.secondary,
                custom_id=f"mgr_edit_pity:{target_user_id}",
            ),
            disnake.ui.Button(
                label="編輯鐵齒",
                style=disnake.ButtonStyle.secondary,
                custom_id=f"mgr_edit_risky:{target_user_id}",
            ),
        )
    ]


def build_admin_embed(resource_type: str, amount: int) -> disnake.Embed:
    label = RESOURCE_LABELS.get(resource_type, resource_type)
    emoji = RESOURCE_EMOJIS.get(resource_type, "")
    text = f"⚙️ 資源管理\n\n當前 {emoji} {label}：{fmt_num(amount)}"
    return disnake.Embed(description=text, color=disnake.Color(0xFFA500))


def build_admin_components(resource_type: str) -> list:
    small = get_env_int("ADMIN_RESOURCE_DELTA_SMALL")
    large = get_env_int("ADMIN_RESOURCE_DELTA_LARGE")
    resource_options = [
        disnake.SelectOption(
            label=f"{RESOURCE_EMOJIS[r]} {RESOURCE_LABELS[r]}",
            value=r,
            default=(resource_type == r),
        )
        for r in ("food", "wood", "knowledge")
    ]
    return [
        disnake.ui.ActionRow(
            disnake.ui.StringSelect(
                custom_id="resource_select",
                placeholder="選擇資源類型...",
                options=resource_options,
            )
        ),
        disnake.ui.ActionRow(
            disnake.ui.Button(
                label=f"+{fmt_num(small)}",
                style=disnake.ButtonStyle.success,
                custom_id=f"resource_add_small:{resource_type}",
            ),
            disnake.ui.Button(
                label=f"+{fmt_num(large)}",
                style=disnake.ButtonStyle.success,
                custom_id=f"resource_add_large:{resource_type}",
            ),
            disnake.ui.Button(
                label=f"-{fmt_num(small)}",
                style=disnake.ButtonStyle.danger,
                custom_id=f"resource_sub_small:{resource_type}",
            ),
            disnake.ui.Button(
                label=f"-{fmt_num(large)}",
                style=disnake.ButtonStyle.danger,
                custom_id=f"resource_sub_large:{resource_type}",
            ),
            disnake.ui.Button(
                label="Set Custom",
                style=disnake.ButtonStyle.secondary,
                custom_id=f"resource_set_custom:{resource_type}",
            ),
        ),
    ]


_RANKING_GEAR_ORDER = ("gathering", "building", "combat", "research")


def build_ranking_text(sliced_rankings: dict, name_map: dict) -> str:
    """Format per-tool-type rankings as a plain text string.

    sliced_rankings: {gear_type: [(user_id, level), ...]} already sliced to top levels.
    name_map: {user_id: display_name}
    Returns a multi-line string ready to send as Discord message content.
    """
    sections = []
    for gear_type in _RANKING_GEAR_ORDER:
        emoji = ACTION_EMOJIS[gear_type]
        label = GEAR_LABELS[gear_type]
        entries = sliced_rankings.get(gear_type, [])
        header = f"{emoji}{label}:"
        if not entries:
            sections.append(f"{header}\n- （尚無玩家）")
        else:
            lines = [header]
            for user_id, level in entries:
                name = name_map.get(user_id, user_id)
                lines.append(f"- Lv{fmt_num(level)}: {name}")
            sections.append("\n".join(lines))
    return "\n".join(sections)
