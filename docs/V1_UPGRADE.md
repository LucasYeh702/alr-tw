# 升級到 1.0.1

1.0.1 的公開升級基線為 1.0.0。升級沒有新增 MCP 工具、必要輸入或儲存遷移。

1. 停止舊寫入程序，完整備份儲存、設定與外部金鑰。
2. 在獨立環境安裝 1.0.1 wheel，執行 `doctor`、MCP 初始化與工具發現。
3. 核對既有研究與原材料期限。以新操作編號套用修正後的查詢及草稿行為，舊操作結果保留原收據。
4. 回退時停止新程序並恢復升級前備份。各版本寫入程序須分開操作。

公開發布閘門以真正隔離安裝的舊、新 wheel 測試寫入、讀取、重播、重新驗證、到期及清除，
固定使用公開 1.0.0 與 0.12.0 作為基線，測試使用合成資料。
從 0.12.0 升級時，另見 [1.0.0 的相容性說明](V1_RELEASE.md)。

## 研究摘要與法規搜尋

持久化研究與證據結構不變。即時 `research_brief` 升為 `alr-tw.research-brief/v2`，
`verified_sources` 改為具主題線索／明確指定的已核對來源清單，
另讀 `pending_relevance_sources` 取得關係待核對的已核對來源；兩組各最多 64 筆。
`verified_source_count` 與 `pending_relevance_source_count` 分別是各組總數，
`omitted_verified_source_count` 與 `omitted_pending_relevance_source_count` 分別計算未列出的數量。
舊版消費者若以 `verified_source_count` 代表所有已核對來源，須改用
`source_verification_passed_count`。兩組均保留 `relevance_confirmed=false`、
`claim_support_authorized=false`，不因分流授權答案或刪除既有證據。

`LawProviderPort` 原 `search` 不變；可選 `search_with_context` 接收 `ranking_query`
原始語境，未實作的提供者沿用 `search`。無明示法條的探索最多六個面向、每面向五個定位，
去重輪流選取總計最多八個定位精確查證；裁判查證上限仍為五件。

## TLR 設定相容性

若未設定 `ALR_TW_TLR_BASE_URL`，預設值改為 `https://tlr.dr-legal.com.tw`。
明確設定的 REST 根網址及其他設定原樣保留。認證、401 回退及適用模式見 [TLR 設定](TLR_PROVIDER.md)。
