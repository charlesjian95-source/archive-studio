# Archive Studio 檔案工具

Windows 10 / 11 64 位元桌面程式。支援 ZIP／RAR／TAR、照片與影片轉檔，以及 PDF 合併、擷取、旋轉、移除與重排。繁體中文介面，檔案均在本機處理。

[下載 Windows 可攜版](https://github.com/charlesjian95-source/archive-studio/releases/latest) · [原始碼](https://github.com/charlesjian95-source/archive-studio)

## 開啟程式

1. 到 Releases 下載名稱含有 `Windows-x64.zip` 的可攜版，並完整解壓縮。
2. 開啟 `ArchiveStudio.exe`。搬移程式時請搬移整個 `ArchiveStudio` 資料夾，讓 `_internal` 保持在 EXE 同層。
3. 要從開始功能表或檔案右鍵開啟，在新版視窗點「Windows 整合」一次，就會建立或更新捷徑。

從原始碼下載的專案請依下方「從原始碼執行與打包」操作。本機最新建置路徑記錄在 `dist\latest.json`。

## 1.12 移除與重排 PDF 頁面

- **移除 PDF 頁面**。加入一份 PDF，輸入像 `2,4-6` 的頁碼，將剩餘頁面依原順序另存。至少需保留一頁。
- **重排 PDF 頁面**。輸入像 `4,1-3` 的順序，每頁需出現一次。也可以按「全部倒序」，例如四頁會填入 `4-1`。
- 兩個工具加入檔案後會顯示總頁數，預設另存為 `原檔名－移除頁面.pdf` 或 `原檔名－重排.pdf`。

適用未加密 PDF，原檔保留。輸出保留頁面內容，書籤、註解、互動表單與數位簽章不會帶到新檔。功能參考 [iLovePDF 移除頁面](https://www.ilovepdf.com/remove-pages)與 [PDF24 重排頁面](https://tools.pdf24.org/en/rearrange-pdf-pages)。

## 1.11 檔名與輸出位置

- **預設檔名**。PDF 工具以第一個來源檔名加上用途，例如 `講義－合併.pdf` 或 `掃描－旋轉.pdf`。調整清單順序會更新自動建議，手動填寫的檔名會保留。
- **輸出前查看檔名**。壓縮、解壓、轉檔及 PDF 工具會在設定區顯示預計輸出的檔名、資料夾或批次數量。已有同名輸出時，另存檔案會自動編號，例如 `講義－合併 (1).pdf`。
- **完成後複製路徑**。單一輸出可複製成品或解壓資料夾的完整路徑，批次操作則可複製整批的輸出資料夾。也可直接開啟輸出位置。

檔案整理與另存流程參考 [iLovePDF 使用指南](https://www.ilovepdf.com/help/documentation)及 [PDF24 PDF 合併](https://tools.pdf24.org/en/merge-pdf)。

## 1.10 旋轉 PDF 頁面

1. 在首頁選「旋轉 PDF 頁面」，加入或拖入一份未加密的 PDF。
2. 選擇向右 90°、向左 90°或旋轉 180°。頁碼留白會旋轉整份，輸入 `2,4-6` 則只旋轉指定頁面。
3. 按「旋轉 PDF」另存新檔。保留原始 PDF、頁數及頁序，頁面內容維持原解析度。

新版保留書籤、註解及互動表單資料。已簽署的文件輸出後需要重新簽署。輸入上限為 512 MB、2,000 頁。功能參考 [iLovePDF 的旋轉 PDF 工具](https://www.ilovepdf.com/rotate_pdf)。

## 1.9.1 Windows 拖放修正

- 修正從檔案總管將檔案或資料夾拖入視窗時，程式可能直接關閉的問題。拖到首頁會依檔案類型開啟對應工具，拖到操作頁則會加入該頁的清單。

## 1.9 PDF 合併、頁面擷取與預覽效能

- **合併 PDF**。在首頁選「合併 PDF」，加入至少兩份 PDF，可用上移或下移調整順序。
- **擷取 PDF 頁面**。選取一份 PDF，輸入例如 `2,4-6`，就能把第 2、4、5、6 頁另存成一份 PDF。
- **照片預覽更快**。原圖與轉檔預覽共用同一次讀取和解碼。本機 2,400 萬像素 JPG 縮小預覽測試的中位數由約 1.07 秒降至 0.66 秒，實際時間視檔案與電腦而異。

合併與擷取適用未加密文件及一般頁面內容。每次最多輸出 2,000 頁，原檔總大小上限為 512 MB。合併及擷取輸出的 PDF 不含原文件的書籤、註解、互動表單或數位簽章。原始 PDF 保留。

流程參考 [iLovePDF 的文件說明](https://www.ilovepdf.com/help/documentation)。PDF 頁面處理由 [pypdf](https://pypi.org/project/pypdf/) 提供。

## 1.8 工具首頁與操作流程

- **先選工具**。首次開啟會列出六個工具。可直接進入「照片轉 PDF」或「影片轉 MP4」，也可以把同類型檔案拖到首頁，自動開啟對應的工具。
- **選檔後再設定輸出**。操作頁中央可選取檔案，上方可切換工具或回到「工具首頁」。切換後仍保留原來的清單和輸出設定。
- **批次影片進度**。轉檔時標示目前正在處理第幾部。輸出資料夾建立後，就能在批次執行期間查看已完成的 MP4。

首頁的工具目錄與專用工作頁參考 [iLovePDF](https://www.ilovepdf.com/)。

## 1.7 MPG／MPEG 轉 MP4

1. 開啟「影片轉檔」，拖入或選取一部以上的 .mpg 或 .mpeg 影片。
2. 選擇儲存位置與速度／大小設定，再按「轉成 MP4」。
3. 完成後可以開啟輸出位置，或在「查看結果」查看各部影片的輸出和失敗原因。

轉成 H.264 視訊及 AAC 音訊，原檔保留，遇到同名 MP4 會自動編號。無聲影片也可以轉換。
影片轉檔使用獨立安裝或下載的 FFmpeg。程式會自動偵測已加入 PATH 的 FFmpeg。若尚未安裝，可按「取得 FFmpeg」，從官方下載頁選 Windows 的 Gyan Essentials ZIP，解壓後按「選擇 FFmpeg」，選取 bin 資料夾內的 ffmpeg.exe。ffprobe.exe 要留在同一資料夾。此設定只要做一次。

## 1.6 照片合併成 PDF

1. 開啟「照片轉檔」並加入照片。JPG、PNG、HEIC 等支援的格式可以混合使用。
2. 將輸出格式選成「PDF（合併）」。選取清單中的照片，使用「上移」或「下移」調整頁序。
3. 設定檔名、儲存位置和版面。紙張可選 A4、Letter 或符合照片，方向可選自動、直向或橫向，邊距可選無、窄或寬。選一張照片即可預覽該頁。
4. 按「合併成 PDF」。每張照片會按清單順序放在一頁，完成後可直接開啟 PDF。

照片會依拍攝方向校正，等比例放入頁面，透明區域使用白底。「符合照片」依每張照片的比例建立頁面，方向隨照片調整。為控制 PDF 大小，嵌入的照片最長邊上限為 3,508 像素。遇到損壞或無法讀取的照片，會指出檔名並停止輸出，以免成品缺頁。同名 PDF 自動編號，原始照片保留。

版面設定參考 [iLovePDF 圖片轉 PDF](https://www.ilovepdf.com/jpg_to_pdf)。

## 1.5 批次處理、內容檢查與新配色

- **批次解壓與轉檔**。在「解壓縮」或「轉換格式」一次選取或拖入多個壓縮包。每個壓縮包各自輸出，同名時自動編號。個別失敗會列在結果裡，其餘檔案繼續處理。RAR 分卷請只加入第一卷。
- **先查看內容**。選取一個壓縮包並點「查看內容」，可搜尋檔名或路徑、查閱原始大小，再決定是否解壓。
- **檢查完整性**。從「查看內容」開啟檢查，會讀取檔案內容但不產生解壓輸出。ZIP 與 RAR 會驗證格式提供的校驗資料。TAR 檢查結構及檔案大小，壓縮的 TAR 也會檢查壓縮串流。
- **照片容量目標**。輸出 JPG、WebP 或 AVIF 時，可以指定每張照片的 KB 上限。程式會在所選尺寸下自動調整品質，預覽與結果會標示仍超過目標的檔案。
- **深青綠介面**。新版使用深青綠標示主要操作與選取位置，統一表格、進度、焦點提示和程式圖示。完成、警告及錯誤仍有各自的文字。

操作參考 [PeaZip 的多檔解壓](https://peazip.github.io/how-to-extract-rar-zip-archives.html)與[內容搜尋](https://peazip.github.io/how-to-open-rar-tar-zip-files.html)、[Bandizip 的完整性檢查](https://en.bandisoft.com/bandizip/help/archive-test/)、[IrfanView 的 JPG 檔案大小設定](https://www.irfanview.com/faq.htm)，以及 [GitHub Primer 的介面色彩](https://primer.style/product/primitives/color/)。

## 1.4：RAR 解壓縮與轉檔

- 新增 RAR3、RAR5 解壓縮，可轉成 ZIP、TAR、TAR.GZ。
- 支援實心壓縮、子資料夾、Unicode 檔名，以及 RAR 密碼輸入（含加密檔名）。密碼不會儲存。
- 支援 RAR 分卷：將全部分卷放在同一資料夾，選擇第一卷，例如 `part1.rar`；舊式 `.rar`／`.r00` 從 `.rar` 開始。
- 選檔清單、拖入、開啟方式和 Windows 右鍵選單均加入 RAR。
- 內附官方免費 UnRAR 7.23，使用可攜版不需另外安裝 WinRAR 或 7-Zip。
- RAR 只支援讀取；輸出格式可選 ZIP、TAR、TAR.GZ，不提供建立 RAR。
- 保留原始檔，檢查內容完整性，拒絕不安全路徑及連結；分卷缺漏、密碼錯誤或檔案損壞會顯示原因。

更新後請使用新版 `ArchiveStudio.exe`，並按一次「Windows 整合」更新本機捷徑與右鍵入口。

## 1.3：外觀更新

- 統一淺色底、圓角卡片、字體層級與間距。
- 功能切換加入圖示與明確選取狀態。
- 加入檔案、一般操作、主要開始按鈕以不同層級呈現。
- 照片頁改為左側清單／設定，右側獨立大預覽。
- 透明照片用棋盤格顯示，方便辨識透明區域與輸出背景。
- 清單改為簡潔表頭與交錯底色。
- 小視窗收起輔助說明，保留清單、設定及預覽空間。
- 更新程式圖示、欄位焦點提示與下拉清單樣式。

## 1.2：照片轉檔與操作體驗

新增「照片轉檔」頁面，支援一次加入多張照片或整個資料夾（含子資料夾）。

- 讀取 JPG/JPEG、PNG、WebP、HEIC/HEIF、AVIF、BMP、TIFF，以及單張 GIF。
- 輸出 JPG、PNG、WebP、AVIF、TIFF、BMP。
- 選取照片後，可切換原圖與轉檔預覽，看到原始尺寸、預計輸出尺寸及估計檔案大小。
- 按「放大」可同時查看原圖與轉檔結果。
- 內建高畫質 JPG、網頁 WebP、透明 PNG、分享用 JPG 快速預設。
- 品質 1–100；可保留原尺寸或限制最長邊，保持比例且不放大小照片。
- JPG/BMP 的透明區域可選白底或黑底；其他支援透明的格式保留透明。
- 依 EXIF 自動校正直向／橫向照片。可選擇保留拍攝資訊（包含位置）；預設不保留拍攝資訊。
- 批次中單張失敗會繼續其他照片，完成後可以查看逐張結果及失敗原因。
- 每批輸出另建新資料夾，同名自動編號；資料夾來源保留原有子資料夾結構。
- 記住照片格式、品質、尺寸、拍攝資訊選項、上次加入的位置與已存在的輸出資料夾。
- Ctrl+O 加入檔案，Ctrl+Shift+O 加入資料夾，Ctrl+Enter 開始，Esc 取消工作。
- 清單中的 Delete 與移出按鈕只移出選取項目；實際檔案保留。
- 開始按鈕只在已有可處理項目時啟用；切換頁面可重新開啟該頁上次完成的輸出。
- 照片與資料夾右鍵加入「使用 Archive Studio 轉換照片」。
- 開始功能表新增「Archive Studio 照片轉檔」，可直接搜尋「照片轉檔」。

單批最多 10,000 張照片；單張最多 6,000 萬像素。
本功能處理單張、標準 8 位元照片。動畫 GIF/WebP、連拍多張 HEIF 與多頁 TIFF 會顯示失敗原因。照片轉檔的來源限支援的圖片格式，PDF 可作為合併輸出。
若保留 EXIF，JPG、PNG、WebP、AVIF、TIFF 可保存支援的拍攝資訊；BMP 不支援這項資訊。
品質調整適用 JPG/WebP/AVIF；PNG/TIFF 使用無損壓縮，BMP 為未壓縮輸出。

操作設計參考官方介紹：
- XnConvert 的批次轉換、可重用預設與尺寸轉換：https://www.xnview.com/en/xnconvert/
- PowerToys Image Resizer 的快速尺寸、等比例縮放與照片右鍵入口：https://learn.microsoft.com/en-us/windows/powertoys/image-resizer

## 1.1 更新

- 介面改為上方功能切換，尺寸、字型與間距隨 Windows DPI 調整。
- 檔案清單會隨視窗伸展；小視窗自動收起輔助說明，保留操作空間。
- 加入空清單提示。
- 對檔案／資料夾按右鍵可以「使用 Archive Studio 壓縮」。
- 對支援的壓縮包按右鍵可以解壓縮或轉換格式，選取內容會自動帶入。
- 透過「開啟方式」啟動支援的壓縮包時，預設進入解壓縮頁面。
- 本程式可加入「開啟方式」清單；不會自動取代既有的預設開啟程式。

首次搬到其他電腦時，開啟程式後按右上方「Windows 整合」，或執行同資料夾的「加入右鍵選單.cmd」。
Windows 11 的舊式右鍵功能可能位於「顯示其他選項」中。
右鍵選單一次帶入一個檔案／資料夾；多個項目可在程式內加入或一起拖入。

## 使用方法

1. 從「工具首頁」選擇你要使用的工具。
2. 加入檔案／資料夾，或將檔案拖進視窗。
3. 選擇名稱、格式、壓縮程度與儲存位置，按下開始。
4. 完成後按「開啟輸出位置」。

壓縮可以同時加入多個檔案與資料夾。解壓縮和轉換可混合加入多個支援的壓縮包，批次轉檔依各來源檔名命名。
「移出清單」及「清空清單」只調整選取項目，不會刪除實際檔案。

## 支援格式

| 操作 | 支援格式 |
| --- | --- |
| 建立壓縮包 | ZIP、TAR、TAR.GZ |
| 解壓縮 | ZIP、RAR3／RAR5、TAR、TAR.GZ，另可讀取 TAR.BZ2、TAR.XZ |
| 格式互轉 | 上述可讀格式轉成 ZIP、TAR 或 TAR.GZ |

ZIP 適合 Windows 分享。TAR 只有打包、不壓縮；TAR.GZ 同時打包與壓縮。
「壓縮包互轉」處理壓縮包格式；照片內容格式請使用獨立的「照片轉檔」頁面。
RAR 支援密碼與分卷讀取；不支援建立 RAR、7Z、建立分卷、加密 ZIP，或寫入密碼。
JPG、MP4、現有壓縮檔等內容可能無法再顯著縮小。

## 檔案保護與限制

- 原始檔保留；遇到同名輸出會自動加上編號。
- 解壓縮永遠另建新資料夾；格式互轉採串流處理，不需先解壓到暫存資料夾。
- 取消或失敗的內容會標記為 .partial 並保留，不會自動清除；介面會顯示位置。
- 不接受壓縮包內的絕對路徑、上層跳轉、符號連結、硬連結、裝置檔、Windows 保留檔名、重複檔名和大小寫衝突。
- 每個壓縮包的未壓縮內容上限 20 GB、最多 100,000 個項目。寫入前會檢查磁碟空間。
- 保留一般檔案內容、結構與檔案修改時間；不保留 NTFS 權限、替代資料串流、檔案擁有者或連結。
- 請避免在執行期間修改來源或輸出資料夾。

## 從原始碼執行與打包

建議使用 Python 3.10。先在 PowerShell 建立獨立環境，再安裝依賴：

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe archive_studio.py
```

測試（介面測試需要可開啟視窗的 Windows 環境）：

```powershell
.\.venv\Scripts\python.exe -m unittest -v test_archive_engine test_archive_batch test_archive_inspection test_rar_support test_launch test_photo_engine test_photo_pdf
.\.venv\Scripts\python.exe layout_regression.py
.\.venv\Scripts\python.exe gui_smoke_test.py
.\.venv\Scripts\python.exe archive_batch_ui_regression.py
.\.venv\Scripts\python.exe test_archive_inspector_ui.py
.\.venv\Scripts\python.exe rar_ui_regression.py
.\.venv\Scripts\python.exe photo_ui_regression.py
.\.venv\Scripts\python.exe -m unittest -v test_video_engine
.\.venv\Scripts\python.exe -m unittest -v test_pdf_tools
```

打包 Windows 可攜版：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe build.py
.\.venv\Scripts\python.exe verify_release.py
.\.venv\Scripts\python.exe test_packaged_launch.py
```

若自行建立環境，先安裝 requirements-build.txt。
build.py 若遇到既有輸出，會建立新版本資料夾，不會清除舊版本。
.test-runs 與 .build 是保留的測試／建置資料，不需要隨程式散布。

主要檔案：
- archive_studio.py：視窗介面
- archive_engine.py：壓縮、解壓與串流轉換
- rar_support.py：RAR3／RAR5、密碼、分卷與單次串流讀取
- photo_engine.py：照片格式轉換、拍攝方向、色彩、尺寸與批次處理
- photo_panel.py：照片清單、預覽、快速預設與逐張結果
- photo_workspace.py：照片頁左右分區配置
- visual_theme.py：共用配色、圓角卡片、按鈕與圖示
- test_archive_engine.py：核心整合測試
- gui_smoke_test.py：介面流程與配置檢查
- build.py：Windows 可攜版打包

本程式使用 Python 的 zipfile、tarfile、tkinter，加上 Pillow、pi-heif（僅讀取 HEIC）、rarfile、PyCryptodome 與官方 UnRAR；EXE 以 PyInstaller 打包。
Python、Tcl/Tk、PyInstaller、Pillow、pi-heif、rarfile、PyCryptodome、UnRAR 及其附帶影像編解碼器的授權資訊見 LICENSES。
UnRAR 的來源、SHA-256 與免費再散布授權位於 vendor/unrar；RAR 測試資料來自 rarfile v4.2，來源與 ISC 授權位於 testdata/rar。

Windows 整合參考：
https://learn.microsoft.com/en-us/windows/win32/shell/context
https://learn.microsoft.com/en-us/windows/win32/shell/app-registration
