---
title: "Module: command-handler"
doc_type: module
last_reviewed: 2026-12-25
source_paths:
  - src/cogs/actions.py
  - src/cogs/general.py
  - src/cogs/player_manager_cog.py
  - src/cogs/ui_renderer.py
---

# Module: command-handler

定義所有 Discord Slash Commands 與互動元件（Button/Dropdown）的路由與處理。

## Slash Commands

| 指令 | 對象 | 行為 |
| :--- | :--- | :--- |
| `/idlevillage` | 所有玩家 | 先補算到期完整週期，再渲染個人主介面（Ephemeral），呼叫 ui-renderer |
| `/idlevillage-ranking` | 所有玩家 | 查詢各工具類型前三等級排行，以 Ephemeral content 回傳；超過 1900 字元時截斷並附上省略說明 |
| `/idlevillage-announcement` | 管理員 | 將當前頻道寫入 `announcement_channel_id`，並發布或刷新村莊公告（Public） |
| `/idlevillage-manage` | 管理員 | 檢查 Dashboard 訊息是否存在（不存在則在當前頻道發送新的），再開啟資源管理介面（Ephemeral） |
| `/idlevillage-manager` | 管理員 | 顯示玩家選擇器（User Select Dropdown，Ephemeral）；選定玩家後顯示完整數據面板，含各欄位編輯按鈕（Ephemeral） |

所有指令必須先檢查 interaction guild 是否等於環境變數 `DISCORD_GUILD_ID`。不符合時拒絕執行。

## 互動元件路由

### 主介面
| 元件 ID | 觸發條件 | 處理邏輯 |
| :--- | :--- | :--- |
| `action_select` | 選擇行動類型 | 若選建設則顯示建設目標 Dropdown；否則直接啟用確認按鈕 |
| `building_target_select` | 選擇建設目標 | 啟用確認按鈕 |
| `confirm_action` | 點擊確認行動 | 呼叫 `player-manager.setAction()`，更新 Embed |
| `burst_execute` | 點擊瞬間行動 | 確認 AP ≥ 1 → 呼叫 `cycle-engine.burst()`，更新 Embed |
| `open_gear_upgrade` | 點擊主介面「🔨 強化工具」 | 渲染工具強化子選單（按鈕狀態見 `discord/ui-renderer.md`） |
| `open_trial_start` | 點擊開啟試煉 | 重讀 active、cooldown 與三種資源，再計算 `max_target`。active、cooldown 或 `max_target == 0` 時返回主介面並顯示對應訊息，不建立空 Select。其餘情況顯示第 0 頁 Ephemeral 目標選單，不扣款 |
| `trial_target_page:{page}` | 點擊上一頁或下一頁 | page 代表 0-based 目的頁。重讀 active、cooldown 與三種資源，再計算 `max_target`。前置條件失效時返回主介面，不建立空 Select。頁碼超界時夾限到最後一頁。此步驟不扣款 |
| `trial_target_select` | 選擇目標 | 將選取值解析為整數，呼叫 `trial-manager.start_trial(db, now, target)`。manager 在寫入鎖內重新驗證。合法級距超過最新上限時回傳 `stale_target`。成功後刷新主介面並觸發 Public 開始通知 |
| `open_auto_tool` | 點擊自動工具 | 渲染自動工具子介面 |

### 自動工具子介面
| 元件 ID | 觸發條件 | 處理邏輯 |
| :--- | :--- | :--- |
| `auto_tool_type_select:{delta}` | 選擇工具 | 重繪子介面，載入該工具可加/可減時數上限（`max_add`／`max_subtract`），保留已選有號 delta（未選為 `none`） |
| `auto_tool_target_select:{tool}:{delta}` | 選擇建設目標（僅啟動建設） | 重繪子介面並記住目標，保留已選有號 delta（未選為 `none`） |
| `auto_tool_add_select:{tool}:{target}` | 選擇時數（閒置＝初始時數；運行中＝加時間） | 重繪子介面並記住有號 delta（正） |
| `auto_tool_sub_select:{tool}:{target}` | 選擇減時數（僅運行中） | 重繪子介面並記住有號 delta（負） |
| `auto_tool_confirm:{tool}:{delta}:{target}` | 點擊確認 | `delta` 為有號時數：工具未運行 → `auto_tool_manager.start(hours=delta)`（要求 ≥1 該工具素材、只扣 1，不吃萬能）；運行中 `delta>0` → `add_time`、`delta<0` → `subtract_time`（純調時間、不碰素材，減到底即停）；失敗顯示統一錯誤且不改狀態；重繪子介面 |
| `back_to_main` | 點擊返回 | 重新渲染主介面 |

開啟主介面（`/idlevillage`、`back_to_main`）時，除補算手動行動外，也對該玩家所有到期自動工具呼叫 `settle_auto_tool_cycles`。詳見 `managers/auto-tool-manager.md`。

### 工具強化子選單
| 元件 ID | 觸發條件 | 處理邏輯 |
| :--- | :--- | :--- |
| `gear_type_select:{mode}:{count}:{ax}` | 選擇工具類型 | 更新強化預覽資訊，保留強化模式、執行次數與抽取條件 |
| `upgrade_mode_select:{gear_type}:{count}:{ax}` | 選擇強化模式（標準 / 墊檔 / 鐵齒） | 更新成本預覽與成功率顯示，保留執行次數與抽取條件；`{gear_type}` 為 `none` 時重繪未選工具類型的子選單 |
| `upgrade_count_select:{gear_type}:{mode}:{ax}` | 選擇執行次數（1 / 5 / 10 / 20 / 無限） | 重繪子選單，保留強化模式與抽取條件；`{gear_type}` 為 `none` 時重繪未選工具類型的子選單 |
| `attempt_upgrade:{gear_type}:{mode}:{count}:{ax}` | 點擊強化 | 重複呼叫 `gear-manager.attempt_upgrade(db, user_id, gear_type, now, mode)`，每次獨立 commit；達到次數或 raise 任何例外時停止，強化失敗不中斷，`inf` 只在 raise 時停止。次數 1 發送 `gear_success`/`gear_fail`，其他次數在至少一次 commit 後發送一則 `gear_batch`。顯示最後一次成功執行的結果；第一次就 raise 時顯示錯誤 |
| `open_auto_affix:{gear_type}:{mode}:{count}:{ax}` | 點擊自動抽取 | 切到自動抽取設定畫面，帶入目前工具與 `{ax}` 的條件 |
| `upgrade_and_extract:{gear_type}:{mode}:{count}:{ax}` | 點擊強化+抽取 | 重讀工具等級與等級上限。未達上限時執行與 `attempt_upgrade` 相同的批次，再重讀一次。已達上限時以 `{ax}` 執行與 `auto_affix_run` 相同的批次，從當下第一個空槽開始；仍未達上限時不抽取。強化與抽取各發送既有事件，先強化後抽取。`{ax}` 不完整，或未達上限且模式或次數為 `none` 時，只重繪子選單 |
| `sacrifice_material:{gear_type}:{mode}:{count}:{ax}` | 點擊獻祭素材 | 開啟獻祭 Modal（`modal_sacrifice:{gear_type}:{mode}:{count}:{ax}`） |
| `modal_sacrifice:{gear_type}:{mode}:{count}:{ax}` | 送出獻祭數量 | 呼叫 `gear-manager.sacrifice_material`，重繪子選單並保留強化模式、執行次數與抽取條件 |
| `open_affix_mgmt:{gear_type}:{mode}:{count}:{ax}` | 點擊詞條管理 | 切到獨立詞條管理畫面，選中目前的工具 |
| `back_to_main` | 點擊返回 | 重新渲染主介面 |

從主介面開啟工具強化子選單時，工具、模式、次數與抽取條件都是未選定。

### 抽取條件代碼

`{ax}` 固定 4 字元，依序為目標效果、目標數值、花費素材、抽取數量。未選定的欄位為 `-`，全部未選定為 `----`。長度或字元不合法時忽略該互動。

| 位置 | 欄位 | 代碼 |
| :--- | :--- | :--- |
| 1 | 目標效果 | `a` 任意、`e` `efficiency`、`m` `material_drop`、`s` `upgrade_success`、`r` `upgrade_material_refund`、`c` `cycle_time_reduce` |
| 2 | 目標數值 | `1` - `5` |
| 3 | 花費素材 | `t` 工具素材、`u` 萬能素材 |
| 4 | 抽取數量 | `o` 僅一格、`a` 所有空格 |

例如 `a3ta` 為任意、3+、工具素材、所有空格。

### 詞條管理畫面

元件 ID 結尾都帶工具強化的 `:{mode}:{count}:{ax}`（模式與次數未選為 `none`）。handler 原樣傳給下一個畫面；值不合法時忽略該互動。下表省略此結尾。

| 元件 ID | 觸發條件 | 處理邏輯 |
| :--- | :--- | :--- |
| `affix_gear_select` | 選擇工具類型 | 重新渲染詞條管理畫面，載入該工具的槽位與現有詞條 |
| `affix_slot_select:{gear_type}` | 選擇要清除的詞條分組 | 選項值 `{affix_type}:{value}` 須為合法類型與 1-5 整數，否則忽略；重新渲染詞條管理畫面，將該分組標記為待清除 |
| `affix_clear:{gear_type}:{affix_type}:{value}` | 點擊清除詞條 | 類型不在合法類型或數值不是 1-5 整數時（含 `none:none` 與舊格式）忽略；否則在該工具現存詞條中找出符合分組、槽號最大的一條，消耗 `AFFIX_CLEAR_COST` 個素材（先扣對應素材，不足由萬能素材補足）並清除；分組已不存在時不清除、只重新渲染 |
| `back_to_gear:{gear_type}` | 點擊返回 | 回到工具強化子選單，保留強化模式、執行次數與抽取條件 |

### 自動抽取設定畫面

元件 ID 結尾都帶工具強化的 `:{mode}:{count}`（未選為 `none`）。handler 原樣傳給下一個畫面；值不合法時忽略該互動。下表省略此結尾。

| 元件 ID | 觸發條件 | 處理邏輯 |
| :--- | :--- | :--- |
| `auto_affix_target/value/material/scope:{gear}:{target}:{value}:{source}:{scope}` | 選擇設定 | 替換所選欄位並保留其他設定 |
| `auto_affix_run:{gear}:{target}:{value}:{source}:{scope}:{expected_slot}:{token}` | 確認批次 | 比對玩家目前完整確認 ID 並先消耗，再驗證目標槽與呼叫 affix-manager。`one` 抽一格，提交後發送 `affix_auto_extracted`。`all` 逐格呼叫，每格獨立 commit，下一格重讀第一個空槽；沒有空槽、該格未抽中或 manager raise 時停止，已完成的格子保留，發送一則 `affix_auto_batch`。完成後回到工具強化子選單並顯示抽取結果；第一格就 raise 時留在設定畫面並顯示錯誤 |
| `back_to_gear` | 點擊返回 | 格式與行為同詞條管理畫面的 `back_to_gear`，`{ax}` 為目前選擇的條件 |

### 自動抽取確認

每次設定畫面渲染都產生 8 字元 URL-safe token，並將 renderer 輸出的完整確認 ID 存入該玩家目前確認表。確認 ID 必須符合 `auto_affix_run:{gear}:{target}:{value}:{source}:{scope}:{expected_slot}:{token}:{mode}:{count}` 且與玩家目前 ID 完全相同。handler 在第一次 await 前消耗 ID。重複、過期、跨玩家或欄位被改寫的 ID 只 defer 並返回。返回工具強化、主介面、其他識別介面、送出設定選單、modal 或重新呼叫 `/idlevillage` 時，handler 在第一次 await 前撤銷該玩家尚未使用的確認。有效 ID 還須包含非負整數 `expected_slot`。目標槽過期與素材不足時回滾並重新渲染新 ID。Manager 在抽選完成後才開啟寫入交易；handler 提交成功後才 dispatch 通知事件，事件類型見路由表 `auto_affix_run` 列。

### 管理員介面（資源管理）
| 元件 ID | 觸發條件 | 處理邏輯 |
| :--- | :--- | :--- |
| `resource_select` | 選擇資源類型 | 顯示當前數量 |
| `resource_add_small` / `_large` | 點擊小額/大額增加 | 使用 `ADMIN_RESOURCE_DELTA_SMALL` / `ADMIN_RESOURCE_DELTA_LARGE` 呼叫 `resource-manager.deposit()` |
| `resource_sub_small` / `_large` | 點擊小額/大額減少 | 使用 `ADMIN_RESOURCE_DELTA_SMALL` / `ADMIN_RESOURCE_DELTA_LARGE` 呼叫 `resource-manager.withdraw()` |
| `resource_set_custom` | 點擊 Set Custom | 開啟 Modal，僅接受 >= 0 的整數，收到輸入後呼叫 `resource-manager` |

### 玩家管理員介面（/idlevillage-manager）
| 元件 ID | 觸發條件 | 處理邏輯 |
| :--- | :--- | :--- |
| `mgr_player_select` | User Select — 選擇目標玩家 | 查詢玩家 DB；玩家不存在回傳錯誤；存在則呼叫 `build_manager_embed()` + `build_manager_components()` 顯示面板 |
| `mgr_edit_gear:{uid}` | 點擊「編輯工具等級」按鈕 | 彈出「編輯工具等級」Modal（4 欄位：採集/建設/戰鬥/研究等級） |
| `mgr_edit_material:{uid}` | 點擊「編輯素材數量」按鈕 | 彈出「編輯素材數量」Modal（5 欄位：採集/建設/戰鬥/研究/萬能） |
| `mgr_edit_pity:{uid}` | 點擊「編輯保底計數」按鈕 | 彈出「編輯保底計數」Modal（4 欄位） |
| `mgr_edit_risky:{uid}` | 點擊「編輯鐵齒失敗累積」按鈕 | 彈出「編輯鐵齒失敗累積」Modal（1 欄位） |
| `mgr_modal_gear:{uid}` | 提交工具等級 Modal | 驗證非負整數 → 呼叫 `player_manager.set_gear_level()` × 4 → 刷新面板 |
| `mgr_modal_material:{uid}` | 提交素材 Modal | 驗證非負整數 → 呼叫 `player_manager.set_material()` × 4 + `set_universal_material()` × 1 → 刷新面板 |
| `mgr_modal_pity:{uid}` | 提交保底 Modal | 驗證非負整數 → 呼叫 `player_manager.set_pity()` × 4 → 刷新面板 |
| `mgr_modal_risky:{uid}` | 提交鐵齒 Modal | 驗證非負整數 → 呼叫 `player_manager.set_risky_failed_levels()` → 刷新面板 |

所有 `mgr_*` 互動均需 guild/admin 雙重驗證。`{uid}` 為目標玩家的 Discord user ID。

## 權限控管

- 管理員指令需驗證 Discord 伺服器管理員權限。
- 管理員指令只允許在 `DISCORD_GUILD_ID` 指定的 Guild 執行。
- 所有玩家互動均為 Ephemeral（只有本人看得見）。
- 公告指令回應為 Public。

## Changelog

- 2026-12-25: 新增 `upgrade_and_extract` 與抽取條件代碼 `{ax}`；自動抽取改由工具強化子選單進出；移除 `affix_extract` 與 `back_to_affix`。

- 2026-11-24: `gear_type_select`、`auto_tool_type_select`、`auto_tool_target_select`、獻祭與詞條管理路由攜帶其他選單的值；改一個選單或從獻祭、詞條管理返回時保留其他選單。

- 2026-10-27: 新增 `upgrade_count_select` 與批次強化；自動抽取選單改為 target/value/material/scope，新增所有空格批次。

- 2026-10-07: `affix_slot_select` 與 `affix_clear` 改以 `{affix_type}:{value}` 分組識別詞條，handler 清除該分組槽號最大的一條。

- 2026-09-30: 新增自動抽取設定選單、確認與返回路由。成本和公告格式分別由 affix-manager 與 notification 擁有。

- 2026-08-15: `open_trial_start` 改為顯示動態目標選單。新增 `trial_target_select` 與 `trial_target_page:{page}` 路由。選取目標後才原子開啟試煉。
- 2026-07-20: Auto-tool routes reworked for pay-as-you-go: `auto_tool_count_select` replaced by `auto_tool_add_select` / `auto_tool_sub_select`; `auto_tool_confirm:{tool}:{delta}:{target}` carries a signed hours delta routed to `start` / `add_time` / `subtract_time`. See `managers/auto-tool-manager.md`.
- 2026-07-17: Added auto-tool routes (`open_auto_tool`, `auto_tool_type_select`, `auto_tool_target_select:{tool}`, `auto_tool_count_select:{tool}:{target}`, `auto_tool_confirm:{tool}:{count}:{target}`); opening the main interface now also settles due auto-tools. See `managers/auto-tool-manager.md`.
- 2026-07-17: `affix_extract`/`affix_clear` 素材消耗改為「先扣對應素材，不足由萬能素材補足」；路由行為不變，僅素材來源擴充。
- 2026-07-14: Historical trial entrypoint migration; the current paginated target flow is documented in the 2026-08-15 entry above.
- 2026-07-14: Historical trial command migration; current routes use `open_trial_start`, `trial_target_page:{page}`, and `trial_target_select`.
- 2026-07-14: `/idlevillage-manager` 編輯素材數量 Modal 新增第 5 個欄位（萬能素材），`mgr_modal_material` 提交流程改為呼叫 `set_material()` × 4 + `set_universal_material()` × 1。
- 2026-07-14: Removed `offering_resource_select` dropdown route and offering resource validation in `confirm_action:` handler.
- 2026-05-22: Added `extract_affix:{gear_type}` and `clear_affix:{gear_type}:{slot_index}` routes for the tool affix system.
- 2026-05-15: Replaced five `/idlevillage-manager` sub-commands with a single unified interface driven by user select + modal edits.
- 2026.05.15: Added `upgrade_mode_select:{gear_type}` interaction route for mode selection. `attempt_upgrade` custom_id now encodes gear_type and mode as `attempt_upgrade:{gear_type}:{mode}`.
- 2026.05.06.01: Official user-facing gear naming changed to tools; command
  handler copy now uses 工具強化 and 工具類型.
- 2026.05.02.00: Removed `/idlevillage-help` command. Removed `refresh` interaction route.
