# 香港仔新聞聚合網（獨立網站部署包）

此壓縮檔包含完整的獨立網站程式碼與 GitHub Actions 每小時自動抓取排程，上載至 GitHub 後即可免費 24 小時運作。

## 包含檔案
- `index.html`：獨立網站主頁（優先讀取同網站每小時更新的 `news.json`，涵蓋 11 間香港傳媒、香港仔及全區 24 條街道篩選，並已過濾地產新聞）
- `news.json`：已預載最新已驗證新聞資料，之後每小時由伺服器自動更新
- `fetch_news.py`：每小時新聞抓取腳本（只使用 Python 標準庫，無需安裝任何套件）
- `.github/workflows/hourly.yml`：GitHub Actions 每小時定時執行與自動發佈設定

## 3 分鐘免費上線步驟（GitHub Pages）
1. 登入 [GitHub](https://github.com/)，建立一個新的公開倉庫（例如 `aberdeen-hk-news`）。
2. 解壓此壓縮檔，將所有檔案（包括隱藏資料夾 `.github/workflows/hourly.yml`）上載至倉庫根目錄。
3. 前往倉庫的 **Settings → Pages**：
   - 在 **Build and deployment → Source** 選擇 **Deploy from a branch**；
   - 分支選擇 `main` 及 `/ (root)`，點擊 **Save**。
4. 前往倉庫的 **Actions** 分頁，啟用工作流程，並可點擊 **每小時更新香港仔新聞 → Run workflow** 立即測試首次背景抓取。
5. 約 1 分鐘後，即可透過 `https://<你的GitHub用戶名稱>.github.io/aberdeen-hk-news/` 瀏覽你的獨立網站。
