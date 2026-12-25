# Changelog

## 2026-12-25

- 工具強化畫面新增「自動抽取」按鈕，直接帶入目前的工具；抽完或返回都回到工具強化畫面。
- 工具強化畫面新增「強化+抽取」按鈕：強化到等級上限後自動抽取詞條，已達上限時直接抽取，沒強化到頂時不抽取。
- 自動抽取的 4 個條件在換工具、獻祭與進出詞條管理時維持不變，並顯示在工具強化畫面；返回主畫面後清空。
- 詞條管理開啟時選中目前的工具，只保留清除詞條；移除「抽取詞條」按鈕與 `AFFIX_EXTRACT_COST` 環境變數。

## 2026-11-24

- 工具強化改工具類型時，強化模式與執行次數維持不變；先選模式或次數再選工具類型也一樣。
- 獻祭素材後、從詞條管理或自動抽取返回工具強化後，強化模式與執行次數維持不變。
- 自動工具改工具或建設目標時，已選時數維持不變。

## 2026-11-16

- 所有顯示的數字加上千分位逗號，例如 `750,000`、`Lv1,024`；涵蓋 Dashboard、主介面、工具強化、詞條、自動工具、管理員介面、排行榜與公告。

## 2026-11-05

- 第 1-4 關通關不再發送「通過第 X 關」公告；升級關通關只發送「升級關通關」公告。
- 建築升級不再發送公告，建築等級改由 Dashboard 查看。

## 2026-10-27

- 試煉目標最小值與級距改為 250000，任一資源庫存需達 260000 才能開啟試煉。
- 工具強化新增「執行次數」選單（1 / 5 / 10 / 20 / 無限），一次按鈕重複強化，失敗不中斷，AP 或素材不足時停止。
- 自動抽取設定畫面合併「目標種類」與「目標效果」為一個選單，新增「抽取數量」選單（僅一格 / 所有空格）。
- 所有空格以相同條件逐格抽取，某格素材耗盡仍未抽中時停止。
- 連續強化與所有空格抽取的結果合併成一則公告，超過 2000 字元時依行拆成多則。

## 2026-10-08

- 試煉達成獎勵改為 25% 平均分給所有貢獻大於 0 的玩家，75% 依貢獻度分配，每人總和無條件進位一次。
- 試煉開始與達成通知改為說明 25% 平均分配、75% 依貢獻度分配。
- 移除「ＡＰ退還」與「素材減免」詞條，抽取與自動抽取只會抽到其餘 5 種，各 20%。
- 已持有的「ＡＰ退還」與「素材減免」詞條改為「素材掉落」，數值與槽位不變。

## 2026-10-07

- 詞條管理畫面改以「類型 + 數值」分組顯示，例如 `週期縮短（+5%） x 10`、`空槽 x 10`，不再顯示槽號。
- 清除下拉改為每組一個選項，清除時移除該組其中一條。
- 修正詞條超過 25 條時無法進入詞條管理畫面。
- 分組超過 25 組時，下拉只列數值最低的 25 組。

## 2026-10-02

- 工具強化畫面的詞條槽改為顯示各詞條合計，不再逐槽列出。
- 詞條管理畫面新增「詞條合計」區塊，逐槽清單保留。
- 詞條名稱統一為四字，介面與頻道通知共用同一份名稱。
- 詞條數值一律顯示為正數，包含素材減免。

## 2026-09-30

- 新增「自動抽取」與效果、數值、素材來源選單。
- 每次消耗 1 工具素材或 5 萬能素材。
- 只使用選定素材，直到達標或素材不足。
- 抽選只填第一空槽，未達標結果全部丟棄。
- 頻道顯示一則結果、抽選次數與素材花費。
- 確認只可使用一次。導覽與設定切換會撤銷舊確認。
- 更新詞條規則與操作文件。

## 2026-09-26

- 工具全部滿級時，主介面「🔨 強化工具」仍可開啟，玩家可繼續使用詞條管理與獻祭素材。

## 2026-08-15

- 試煉目標改為每 25000 點一個可選級距。
- 每種扣款資源保留 10000。
- 試煉目標選項超過 25 項時使用分頁。
- 試煉開啟流程使用原子交易避免並發重複扣款。

## 2026-08-09

- 村莊試煉達成公告每行欄位順序調整，由「玩家名稱：貢獻 X，獲得 Y 個」改成「貢獻 X (Y 素材)：玩家名稱」，跨行仍依貢獻降冪排序。

## 2026-08-08

- 村莊試煉達成公告不再用 `<@user_id>` mention 標示參與者，改成顯示玩家名稱（先查 Discord member 快取，查無再即時解析，皆失敗才退回顯示 user_id）。

## 2026-07-20

- 自動工具改為「隨用隨扣」素材：啟動時只扣 1 個該工具素材（涵蓋第一個小時），之後每小時開始再扣 1 個；不再一次預付全部。
- 某個小時要扣素材時手上沒有該素材，自動工具立即中斷並釋放工具。
- 自動工具剩餘運行時間改為玩家自訂、與素材脫鉤：運行中可隨時加時間（不超過上限）或減時間，減到底即停止。
- 自動工具最長運行時間上限由 6 小時提高到 24 小時。
- 自動工具子介面改版：啟動選初始運行時數，運行中提供「加時間 / 減時間」下拉，並顯示手上素材可再撐幾小時。

## 2026-07-17

- 新增「自動工具」：主介面 `⚙️ 自動工具` 按鈕可對閒置工具掛載背景行動流。花費該工具的專屬素材啟動（不可用萬能素材），每 1 素材運行 1 小時，單一工具剩餘時間上限 6 小時，運行中可補充。
- 自動工具效果完全等同玩家手動行動：獨立的結算週期計時，各自計算效率、資源消耗（資源不足同樣產出減半）、素材掉落、關卡進度與村莊試煉貢獻（歸於該玩家），並觸發建築升級。
- 建設自動工具需選目標建築；研究自動工具灌研究所。
- 互斥規則：正在自動運行的工具不能被選為手動行動，反之亦然；同一工具不能同時開兩個自動工具。行動下拉會排除運行中的自動工具。
- 萬能素材（`materials_universal`）現在也能用於詞條抽取與清除的素材消耗，不再僅限工具強化。規則與強化一致：先扣該工具類型自身素材，不足差額才由萬能素材補足；兩者相加仍不足時無法執行該動作，且不扣除任何素材。獻祭素材仍不吃萬能素材。

## 2026-07-15

- Village Dashboard's "🏆 試煉" line is now always shown instead of being omitted while no trial is active. It switches between the existing progress display (active), `⏳ 可於 <t:...:t> 後開啟`（fixed clock time, not a countdown）while in cooldown, `⚠️ 資源不足，尚無法開啟` when no resource type can currently afford a trial, and `✅ 可開啟試煉` when one can be started. `/idlevillage`'s Ephemeral main interface is unaffected — it keeps relying on the "🏆 開啟試煉" button's disabled state instead.

## 2026-07-14

- Added "萬能素材" (universal material), a 5th material type (`materials_universal`) currently unobtainable through any drop or acquisition path (admin-only, via `/idlevillage-manager`). During gear upgrade (standard/buffer/risky), if the tool type's own material is insufficient, universal material automatically covers the shortfall; own-type material is always spent first. If the combined total is still short, the upgrade cannot proceed (no AP or material spent). The `upgrade_material_refund` affix only refunds the own-type-sourced portion of the cost, never the universal-sourced portion. Sacrifice and affix extract/clear are unaffected. `/idlevillage` and the gear upgrade sub-menu now show universal material holdings; `/idlevillage-manager`'s material edit modal gains a 5th field for it.
- Removed the "奉獻" (Offering) action system entirely: `village_state.offering_accumulator` column, `OFFERING_THRESHOLD_PER_PLAYER` env var, offering settlement logic, offering-threshold public notification, and the action dropdown option / resource-select dropdown / Dashboard progress line in the UI. Players are back to the original 4 actions (採集/建設/戰鬥/研究).
- Added a village trial system: a "🏆 開啟試煉" button on `/idlevillage` (disabled unless a trial can currently be started, including "no resource type can afford it") instantly opens a global village trial with a fixed target of `TRIAL_TARGET_AMOUNT` (default 50000) — no player input at all. The village resource type spent is chosen automatically (uniformly at random among food/wood/knowledge, whichever can currently afford the amount); the opener's identity is not recorded or announced. While active, every player's action output (any type, full/partial cycles, and burst) counts toward the same shared progress counter, running in parallel with and independent of the stage system. Reaching the target within `TRIAL_DURATION_SECONDS` (default 12h) splits the target/100 universal material among participants by contribution ratio, each share individually rounded up; missing the deadline forfeits the spent resource (no refund) and blocks a new trial for `TRIAL_COOLDOWN_SECONDS` (default 12h). Dashboard and `/idlevillage` show trial progress and personal contribution, without naming the resource type (to avoid implying the goal is a single-resource collection target); public notifications fire on start, success, and failure.
- `.env` is now optional: any key left blank or missing falls back to its default value in `.env.example` (previously the app required every key to be explicitly set).

## 2026-06-27

- Gear upgrade interface: both dropdowns (tool type and upgrade mode) now start with no pre-selected item when first opened, showing only placeholder text. Matches the action select dropdown behavior.
- Affix management interface: the tool type dropdown also starts with no pre-selected item when first opened.
- Clicking "← 返回" from blank affix state now navigates back to blank gear upgrade state (instead of doing nothing).

## 2026-06-23

- Added `/idlevillage-ranking` slash command. Displays each tool type's top-3 distinct gear levels and all players at those levels. Players at gear level 0 are excluded. Same-level players are all listed; levels are sorted descending with a stable secondary sort by user ID. Output uses Ephemeral content (plain text, not embed). Truncates at 1900 characters with a notice if the output is unusually long.

## 2026-06-16

- Personal info AP line now shows when the next AP will recover: `⚡ AP：{n} / 24（下次：<t:unix:R>）`. The timestamp uses Discord relative format. Hidden when AP is already at cap.

## 2026-06-07

- Gear upgrade interface can now be opened even when AP is 0; the 🎲 強化工具 button inside remains disabled when AP is insufficient.
- Unified gear action button labels to `{icon}+四字` format: `🎲 強化工具`, `🩸 獻祭素材`, `✨ 抽取詞條`, `🗑️ 清除詞條`.
- Replaced per-slot "清除槽 N" buttons with a single `🗑️ 清除詞條` button. Clicking it re-renders the interface with a dropdown listing current affixes; selecting one executes the clear.

## 2026-05-31

- Added "🩸 獻祭素材" button to the gear upgrade sub-menu. Players select a gear type (which determines the material type consumed), then enter a quantity via a Discord Modal. Each material sacrificed increases `risky_failed_levels` by 1 (+0.01% permanent success rate bonus). No AP is consumed, no public announcement is made — only the player's gear embed updates to reflect the result. Insufficient materials or invalid input shows an error message in the embed.
- Risky mode upgrade success now rolls +1/+2/+3 at 50/35/15% (previously always +1). The random gain is unconditional — pity state does not affect the probability. Research institute level cap is still precondition-only and does not truncate multi-level results.
- Gear upgrade success notifications now show the actual new level reached (e.g. Lv5 → Lv8 on a +3 roll), instead of always showing the attempted target (Lv5 → Lv6).

## 2026-05-23

- Added new "奉獻" (Offering) action type — the 5th action. Players select one village resource (food/wood/knowledge) to consume each cycle; cost equals the sum of their 4 productive action outputs. Village-wide accumulator tracks all contributions across resource types. When accumulator reaches `OFFERING_THRESHOLD_PER_PLAYER × total players`, all players receive +1 to each of the 4 material types and the accumulator resets. Dashboard and main UI show accumulator progress. A public announcement fires on threshold trigger.
- Fixed `upgrade_cost_reduce` affix display sign: gear embed and affix notifications now show `-X%` instead of `+X%` for this affix type, matching the spec.

## 2026-05-22

- Affix extract/clear actions now post a public announcement showing the player name, gear type, and the affix type and value drawn or removed.
- Added tool affix slot system for all four gear types (gathering / building / combat / research). Each gear level 5+ unlocks one affix slot (every 5 levels). Players can spend materials to extract a random affix (1–5%, 7 types) or clear an existing slot. Affixes boost efficiency, material drop rate, upgrade success rate, upgrade cost reduction, AP refund chance, material refund chance, or cycle time reduction. Risky mode failure now clears all affixes for that gear type. Burst settle applies affixes from the current action's gear type.

## 2026-05-16

- Fixed risky mode upgrade Dropdown description: removed stale `成功無保底時 +1~+3` text (feature removed 2026-05-15) and added failure note that gear level and pity both reset to zero.
- Gear upgrade embed: success rate line now shows both pity and risky bonus components (`+保底X% +鐵齒Y%`); two detail lines (保底率、鐵齒率) are inserted below for normal/risky modes; bottom 鐵齒等級 line removed.
- Standard upgrade (normal mode) success rate now includes `risky_failed_levels × 0.0001` bonus, same as risky mode. `get_upgrade_info()` returns `risky_failed_levels` and `risky_bonus_pct` for normal mode. UI embed displays the risky bonus line in normal mode.

## 2026-05-15

- Simplified risky mode success: removed pity=0 random multi-level gain (+1/+2/+3 at 60/30/10%); success now always grants exactly gear +1 regardless of pity state. Failure behavior and success rate formula unchanged.
- Replaced five `/idlevillage-manager` sub-commands with a single unified interface: admin selects a player via User Select dropdown, views a full stats panel (embed), and edits any field via Modal dialogs. Extracted `_fetch_player_data()` helper to eliminate duplicated DB query logic; `on_modal_submit` now defers with `ephemeral=True` to keep admin operations private.
- Added `/idlevillage-manager` admin slash command with five subcommands (`player-view`, `player-gear`, `player-material`, `player-pity`, `player-risky`) to view and set individual player stats directly. Also added `set_material` and `set_risky_failed_levels` setters to `player_manager`.
- Completed risky mode enhancements: risky failures now reset gear and pity to zero while adding the pre-reset gear level to `risky_failed_levels`; risky success rate uses permanent failed-level bonus; pity-free risky successes can gain multiple levels.
