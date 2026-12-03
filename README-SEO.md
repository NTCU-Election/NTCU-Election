# ECS v1.1 — 自動化 Google 搜尋探索版

## 首次部署（只需一次）
1. 解壓縮 ZIP，將所有內容合併至 GitHub 儲存庫根目錄，包含隱藏的 `.github/workflows/pages.yml`。建議 GitHub Desktop；不要刪除原資料或重新初始化後台。若線上 JSON 比本包新，保留線上最新版。
2. GitHub Settings → Pages → Build and deployment → Source 選 GitHub Actions（不再使用 Deploy from a branch）。確認 Actions 已啟用，且 main 為發布分支。
3. Actions → Build and deploy ECS Pages → Run workflow → main。確認 build、deploy 均成功。若有其他 Pages 發布 workflow，先停用以避免競爭。
4. 檢查首頁、個別文件及 sitemap.xml、sitemap.txt，於 Search Console 提交。

## 日後更新
只需從原後台匯出並替換 `data/public.json`，提交至 main。每次提交自動重建靜態頁、XML/TXT/HTML Sitemap，清除不再出現在公開 JSON 的詳細頁，再驗證並發布同一份 artifact。無須本機 Python 或提交生成結果。若建置失敗，舊部署仍可能在線；請立即修正並重新部署。已下架資料仍可能存在 Git 歷史或搜尋引擎快取，並非機密資料刪除工具。

## 維護
主要頁面版型以 tools/*.template.tpl 為準；修改版型須修改模板。保留既有動態網址及 JSON 格式。發布 artifact 不包含 tools、README 或 .github。工作流程不回寫儲存庫，不需額外 token。根目錄 robots.txt 屬網域層級，未修改。Google 是否索引仍須 Search Console 驗證。

本機選用測試：`python tools/build_seo.py`，再執行 `python tools/stage_site.py _site`。
