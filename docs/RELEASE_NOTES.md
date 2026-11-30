# v1.0.1

套件與 MCP 版本 `1.0.1`。
託管 TLR 使用 `https://tlr.dr-legal.com.tw` REST 主機根網址；在 `hybrid_verified`
模式可透過 `ALR_TW_TLR_API_KEY` 設定 Bearer key。未設定 key 時不送出 Authorization
header；TLR 401 時普通裁判召回回退官方搜尋並標示語意召回降級，歷審查詢則無法取得 TLR 結果。
`synthetic` 與 `official_only` 不呼叫 TLR。既有來源查證與 evidence 授權邊界不變。

[1.0.1 功能與限制](V101_RELEASE.md)／[TLR 設定](TLR_PROVIDER.md)／[1.x 契約](V1_CONTRACT.md)／[升級指南](V1_UPGRADE.md)。
