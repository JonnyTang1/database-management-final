"""模擬資料產生器（python manage.py generate_data）。

- nyc311.py   ：讀取 NYC 311 路樹相關案件 CSV，對應到資料庫中最近的路樹
- simulate.py ：以時間軸模擬使用者、認養、案件、許願等 15 張資料表
- behavior.py ：產生 MongoDB 的使用者行為紀錄（搜尋、地圖瀏覽、檢視路樹）
- texts.py    ：日誌、處理結果、審核意見等中文文字範本

產生原則與各項機率分布見 docs/data_generation.md。
"""
