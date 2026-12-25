---
title: "工具強化畫面直接自動抽取"
status: Refactored
created: 2026-12-25
doc_type: change
last_reviewed: 2026-12-25
source_paths:
  - .env.example
  - docs/README.md
  - docs/changelogs/2026-12-25-streamline-auto-affix.md
  - docs/discord/command-handler.md
  - docs/discord/notification.md
  - docs/discord/ui-renderer.md
  - docs/engine/formula.md
  - docs/managers/affix-manager.md
  - docs/managers/player-manager.md
  - src/cogs/actions.py
  - src/cogs/ui_renderer.py
  - src/core/config.py
  - src/core/notification.py
  - src/managers/affix_manager.py
  - tests/support.py
  - tests/test_affix_manager.py
  - tests/test_discord_commands.py
  - tests/test_discord_notifications.py
scope: "Tracks this change from design through review."
---

## Problem Statement

> 調整現在的自動抽取選單
> 要解決的問題
> 1. 選單太深了，要點很多次才能到自動抽取磁條部分
> 2. 流程不順，玩家常用的流程是自動強化(強化到頂) -> 抽取到頂 -> 強化下一個工具(強化+抽取)

每按一次按鈕或選一次選單算 1 步。第一個工具強化到頂並抽滿詞條需要 13 步，之後每個工具 11 步。

- 進入詞條管理時，已選的工具被清空。
- 每次進入自動抽取，4 個條件都要重選。
- 抽完停在詞條管理，要先返回才能強化下一個工具。

## Recommended Direction

```
🔨 工具強化
抽取設定：任意 3+ ｜ 工具素材 ｜ 所有空格

[選擇工具類型]
[選擇強化模式]
[選擇執行次數]
[🎲 強化工具] [✨ 自動抽取] [🔁 強化+抽取]
[🔮 詞條管理] [🩸 獻祭素材] [← 返回]
```

- 自動抽取：從工具強化畫面直接進入並帶入目前的工具。抽完或返回都回到工具強化畫面。
- 抽取條件：換工具、獻祭、進出詞條管理時保留。返回主畫面後清空。
- 強化+抽取：依模式與次數強化，到達等級上限後用抽取設定填詞條。
  - 工具已達上限時直接抽取。
  - 沒強化到頂時不抽取。
- 詞條管理：開啟時帶入目前的工具，只負責查看與清除。

第一個工具 11 步，之後每個工具 2 步（選工具、按「強化+抽取」）。

### Alternatives

| 方向 | 結果 |
| :--- | :--- |
| A：工具強化畫面加「自動抽取」與「強化+抽取」，條件隨畫面保留（選定） | 之後每個工具 2 步 |
| B：只加「自動抽取」捷徑，條件隨畫面保留 | 之後每個工具 4 步 |
| C：把 4 個抽取條件放進工具強化畫面 | 超過 5 列 |

- 選 A：玩家的流程對每個工具重複「強化+抽取」，合併按鈕對應這個流程。
- 排除 B：每個工具仍要進出自動抽取畫面。
- 排除 C：工具強化已有 3 個選單，加 4 個條件選單與按鈕列共 8 列，Discord 上限為 5 列。

## Key Assumptions

- 玩家對四個工具多數沿用同一組抽取條件。
- 玩家不需要以 1 個萬能素材單抽一次。

## Clarifications

- Q: 沒強化到頂時，「強化+抽取」要不要繼續抽取？ / A: 不抽取。
- Q: 詞條管理的「抽取詞條」是否還需要？ / A: 不需要，移除。自動抽取設為「任意、1+、僅一格」時結果相同。
- Q: 移除單抽後，萬能素材的抽取費用？ / A: 維持自動抽取的每次 5 個。

## MVP Scope / Not Doing

MVP Scope:

- 工具強化畫面的「自動抽取」與「強化+抽取」按鈕，以及抽取設定顯示。
- 抽取條件跨畫面保留。
- 詞條管理帶入目前工具，移除「自動抽取」與「抽取詞條」。
- 刪除只供「抽取詞條」使用的 manager 函式、通知事件與環境變數。

Not Doing:

- 不把抽取條件存入資料庫。
- 不改變自動抽取的抽選規則、成本與通知格式。
- 不自動切換到下一個工具。
- 不在畫面顯示按鈕停用原因。

## Architecture Decisions

- 抽取條件由 custom_id 攜帶，沿用強化模式與執行次數的既有慣例。
  - 工具強化與詞條管理畫面以 4 字元代碼 `{ax}` 攜帶，格式見 `docs/discord/command-handler.md`「抽取條件代碼」。
  - 不沿用自動抽取畫面的完整欄位：`affix_clear` 加上完整欄位最長 103 字元，超過 Discord 的 100 字元上限。
  - 自動抽取畫面的 `auto_affix_*` 選單與 `auto_affix_run` 格式不變。
  - 編碼與解碼函式都放在 `src/cogs/ui_renderer.py`，`actions.py` 引用。
- 段數不符的舊格式 custom_id 沿用現有行為：忽略。
- 自動抽取畫面的返回按鈕改用既有的 `back_to_gear`，刪除 `back_to_affix`。
- `attempt_upgrade` 與 `auto_affix_run` 的批次迴圈各抽成 `ActionsCog` 的一個 helper，`upgrade_and_extract` 依序呼叫兩者。manager 介面不變。
- `upgrade_and_extract` 每次執行都重讀工具等級與等級上限，不信任畫面上的狀態。
  - 強化與抽取各發送既有通知事件，不新增事件類型。
- 自動抽取失敗（第一格就 raise）時：
  - 從 `auto_affix_run` 觸發：沿用現有行為，留在自動抽取畫面並顯示錯誤。
  - 從 `upgrade_and_extract` 觸發：在工具強化畫面的結果區顯示錯誤。
- 刪除 `extract_affix`、`affix_extracted` 與 `AFFIX_EXTRACT_COST`。移除「抽取詞條」後沒有呼叫端。
  - 部署環境仍設定 `AFFIX_EXTRACT_COST` 時不影響啟動，config 只檢查必要的 key 是否存在。

## Tasks

依賴圖（Task 1-3 都改 `ui_renderer.py` 與 `actions.py`，依序執行；Task 4、5 可平行）：

```
Task 1 (carry state) -> Task 2 (direct entry) -> Task 3 (upgrade + extract)
                                              -> Task 4 (remove extract_affix)
                                              -> Task 5 (remove affix_extracted)
```

- [x] Task 1: 抽取條件跨畫面保留（`src/cogs/ui_renderer.py`、`src/cogs/actions.py`；tests: `tests/test_discord_commands.py`、`tests/test_discord_notifications.py`）
  - AC: 編碼與解碼函式符合「抽取條件代碼」表。每個合法組合（含未選定）編碼後解碼得到原值；長度不是 4 或含未定義字元時解碼失敗。
  - AC: 工具強化與詞條管理路由表中帶 `{ax}` 的既有元件（`upgrade_and_extract` 與 `open_auto_affix` 除外）依新格式輸出與解析，`{ax}` 不合法時忽略該互動。
  - AC: 改工具類型、強化模式、執行次數、獻祭、強化、清除詞條、進出詞條管理後，抽取條件不變。自動抽取的進出與 `back_to_affix` 維持現有格式，由 Task 2 改寫。
  - AC: 工具強化 Embed 在選定工具後顯示抽取設定列，格式見 `docs/discord/ui-renderer.md`。
  - AC: 所有 custom_id 在最長組合下不超過 100 字元。
- [x] Task 2: 工具強化畫面直接進入自動抽取，詞條管理只保留清除（`src/cogs/ui_renderer.py`、`src/cogs/actions.py`；tests: `tests/test_discord_commands.py`）
  - AC: 工具強化畫面有兩列按鈕，順序與停用條件見 `docs/discord/ui-renderer.md`；`🔁 強化+抽取` 由 Task 3 加入。
  - AC: 開啟自動抽取時帶入目前的工具，4 個選單預先選中 `{ax}` 的條件。
  - AC: 自動抽取畫面的返回按鈕為 `← 返回工具強化`，回到工具強化畫面並保留目前選擇的條件。
  - AC: `auto_affix_run` 完成後回到工具強化畫面，結果區顯示抽取結果，`{n}` 不計入未抽中的格子；第一格就 raise 時留在自動抽取畫面。
  - AC: `open_affix_mgmt` 開啟時選中目前的工具。
  - AC: 詞條管理的按鈕只有 `🗑️ 清除詞條` 與 `← 返回`。
  - AC: `affix_extract:`、`extract_affix:`、`back_to_affix:` 的 handler 與註冊已刪除。檢查：`grep -rn "affix_extract:\|\"extract_affix:\|back_to_affix" src/ tests/` 無命中。
  - AC: `tests/test_discord_commands.py` 內斷言畫面沒有 `extract_affix` 按鈕的檢查改為斷言詞條管理只有兩個按鈕；`TestAffixHandlerNotification` 的 docstring 只描述 `clear_affix`。
  - AC: 從自動抽取畫面返回工具強化時撤銷該玩家尚未使用的確認。`test_returning_to_affix_management_invalidates_pending_confirmation` 與 `test_navigation_invalidation_is_per_user` 改用 renderer 輸出的 `back_to_gear:` ID，保留原斷言。
- [x] Task 3: 強化+抽取（`src/cogs/ui_renderer.py`、`src/cogs/actions.py`；tests: `tests/test_discord_commands.py`）
  - AC: `🔁 強化+抽取` 位於第一列按鈕的第三個，停用條件見 `docs/discord/ui-renderer.md`。
  - AC: 未達上限時依模式與次數強化。強化後到達上限才抽取；沒到達時不抽取、不扣抽取素材，結果區顯示未抽取。
  - AC: 已達上限時不呼叫 `attempt_upgrade`，直接抽取；模式與次數未選定也可執行。
  - AC: 強化與抽取各發送與單獨執行時相同的通知事件，順序為先強化後抽取。
  - AC: 條件不完整、未達上限且模式或次數未選定時，不執行強化與抽取。
  - AC: `attempt_upgrade` 與 `auto_affix_run` 的既有行為測試通過。
- [x] Task 4: 刪除 `extract_affix` 與 `AFFIX_EXTRACT_COST`（`src/managers/affix_manager.py`、`src/core/config.py`；另改 `.env.example`、`tests/support.py`、`tests/test_affix_manager.py`）
  - AC: `grep -rnw "extract_affix\|AFFIX_EXTRACT_COST" src tests .env.example` 無命中。
  - AC: 以 `extract_affix` 準備資料的 `clear_affix` 等測試改用其他方式準備資料並保留原斷言；只刪除驗證 `extract_affix` 本身的測試。
- [x] Task 5: 刪除 `affix_extracted` 通知事件（`src/core/notification.py`；tests: `tests/test_discord_notifications.py`）
  - AC: `grep -rnw "affix_extracted" src tests` 無命中。
  - AC: `affix_cleared` 的通知文字不變。

## Plan Review Issues

- [x] [Minor] Plan Issue 1: Task 1 的 AC「開啟自動抽取時，4 個選單預先選中 `{ax}` 的條件」與「路由表中帶 `{ax}` 的既有元件」要求 Task 1 改寫的入口，Task 2 會刪除。
  - 證據：Task 1 時唯一的自動抽取入口是詞條管理的 `open_auto_affix:{gear}:{mode}:{count}`（`src/cogs/ui_renderer.py:887`、`src/cogs/actions.py:676-682`）。Task 2 把它移除，改由工具強化畫面進入。
  - 證據：工具強化路由表的 `open_auto_affix:{gear_type}:{mode}:{count}:{ax}` 是 Task 2 才加入的按鈕。Task 1 AC 仍把它列入「既有元件」。
  - 證據：Task 1 時自動抽取畫面的返回鍵仍是 `back_to_affix:{gear}:{mode}:{count}`（`src/cogs/ui_renderer.py:1003`）。計畫沒有定義它在 Task 1 是否攜帶 `{ax}`，Task 2 又刪除它。
  - 修正：把「開啟自動抽取時預選 `{ax}`」移到 Task 2。Task 1 的路由 AC 排除 `open_auto_affix`。
- [x] [Minor] Plan Issue 2: Task 4 的 grep AC 涵蓋 `tests`，會命中 Task 2、Task 4 都沒列入的測試。
  - 證據：`tests/test_discord_commands.py:1692` 的 `self.assertFalse(any("extract_affix" in cid ...))` 在 `grep -rnw "extract_affix"` 下命中。刪除 handler 後這條測試仍通過，Task 2 不會改它。
  - 證據：Task 2 的 grep 只查 `src/`。Task 4 的檔案清單沒有 `tests/test_discord_commands.py`。Task 3 與 Task 4 平行時同時改這個檔案。
  - 修正：Task 2 刪除該斷言，並把 Task 2 的 grep 範圍改為 `src/ tests/`。
- [x] [Minor] Plan Issue 3: 「返回工具強化時撤銷確認」沒有 AC，現有撤銷測試在 Task 2 後會失敗。
  - 證據：`tests/test_discord_commands.py:2321` `test_returning_to_affix_management_invalidates_pending_confirmation` 與 `:2418` `test_navigation_invalidation_is_per_user` 用 `back_to_affix:research` 觸發撤銷。刪除 `back_to_affix:` 前綴後 `_is_own_button` 不再認得它（`src/cogs/actions.py:35`、`:86-87`），不會撤銷也不會 defer。
  - 證據：`docs/discord/command-handler.md`「自動抽取確認」改為「返回工具強化…撤銷」，Task 2 的 AC 沒有驗證這條規則。
  - 修正：Task 2 加 AC：兩個測試改用自動抽取畫面 renderer 輸出的 `back_to_gear:...` ID，保留原斷言。
- [x] [Minor] Plan Issue 4: Task 4 的 grep AC 會命中 `tests/test_discord_commands.py` 的 docstring，Task 2 的 grep 抓不到它。
  - 證據：`tests/test_discord_commands.py:2709` 為 `"""extract_affix and clear_affix handlers dispatch notification events on success."""`。`grep -rnw "extract_affix"` 命中這行。
  - 證據：Task 2 的 grep 模式是 `affix_extract:\|"extract_affix:\|back_to_affix`，不命中這行。`TestAffixHandlerNotification` 仍有 `clear_affix` 測試，Task 2 刪除抽取測試後類別保留，docstring 也留著。
  - 證據：Task 4 的檔案清單沒有 `tests/test_discord_commands.py`。Task 3 與 Task 4 平行時同時改這個檔案。
  - 修正：Task 2 把該 docstring 改為只描述 `clear_affix`，並在 Task 2 的 AC 註明。
- [x] [Minor] Plan Issue 5: 結果區 `✨ 抽到 {n} 個詞條` 的 `{n}` 沒有定義，照 `committed` 筆數計算會多算。
  - 證據：`src/cogs/actions.py:758-760` 先 `committed.append(result)`，再在 `not result.get("affix")` 時停止。所有空格耗盡素材時，最後一筆是未抽中的結果。
  - 證據：`src/managers/affix_manager.py:192-201` 未抽中時回傳 `"affix": None`，素材已扣、槽位保持空的。僅一格未抽中時 `committed` 也有 1 筆。
  - 證據：`docs/discord/ui-renderer.md` 結果表只寫「至少執行一格」顯示 `✨ 抽到 {n} 個詞條`。以筆數計算時，玩家沒抽到詞條也會看到「抽到 1 個詞條」。
  - 修正：`docs/discord/ui-renderer.md` 定義 `{n}` 為 `affix` 非空的筆數。Task 2 的 AC 加一條：最後一格未抽中時，`{n}` 不計入該格。

## Review Issues

無
