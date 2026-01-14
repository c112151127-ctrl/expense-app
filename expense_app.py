import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import sqlite3
import csv
from datetime import datetime, date
from dataclasses import dataclass
from typing import List, Optional

DB_NAME = "expense_tracker.db"

CATEGORIES = ["飲食", "交通", "娛樂", "學習", "其他"]
TYPES = ["支出", "收入"]


def start_of_today() -> str:
    # SQLite 用 ISO 字串方便比對
    return datetime.combine(date.today(), datetime.min.time()).strftime("%Y-%m-%d %H:%M:%S")


def start_of_month() -> str:
    d = date.today()
    return datetime(d.year, d.month, 1, 0, 0, 0).strftime("%Y-%m-%d %H:%M:%S")


@dataclass
class Record:
    id: int
    dt: str
    rtype: str
    category: str
    amount: float
    note: str


class ExpenseDB:
    def __init__(self, path: str = DB_NAME):
        self.conn = sqlite3.connect(path)
        self.conn.execute("PRAGMA foreign_keys = ON;")
        self._init_schema()

    def _init_schema(self):
        self.conn.execute("""
        CREATE TABLE IF NOT EXISTS records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            dt TEXT NOT NULL,
            type TEXT NOT NULL,
            category TEXT NOT NULL,
            amount REAL NOT NULL,
            note TEXT NOT NULL
        );
        """)
        self.conn.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        """)
        self.conn.commit()

    def add_record(self, rtype: str, category: str, amount: float, note: str):
        dt = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.conn.execute(
            "INSERT INTO records(dt, type, category, amount, note) VALUES(?,?,?,?,?)",
            (dt, rtype, category, amount, note)
        )
        self.conn.commit()

    def delete_record(self, rid: int):
        self.conn.execute("DELETE FROM records WHERE id = ?", (rid,))
        self.conn.commit()

    def list_records(self) -> List[Record]:
        cur = self.conn.execute(
            "SELECT id, dt, type, category, amount, note FROM records ORDER BY dt DESC"
        )
        return [Record(*row) for row in cur.fetchall()]

    def sum_today_spend(self) -> float:
        cur = self.conn.execute(
            "SELECT COALESCE(SUM(amount),0) FROM records WHERE type='支出' AND dt >= ?",
            (start_of_today(),)
        )
        return float(cur.fetchone()[0])

    def sum_month_spend(self) -> float:
        cur = self.conn.execute(
            "SELECT COALESCE(SUM(amount),0) FROM records WHERE type='支出' AND dt >= ?",
            (start_of_month(),)
        )
        return float(cur.fetchone()[0])

    def get_budget(self) -> float:
        cur = self.conn.execute("SELECT value FROM settings WHERE key='monthly_budget'")
        row = cur.fetchone()
        if not row:
            return 0.0
        try:
            return float(row[0])
        except ValueError:
            return 0.0

    def set_budget(self, value: float):
        self.conn.execute(
            "INSERT INTO settings(key,value) VALUES('monthly_budget',?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (str(value),)
        )
        self.conn.commit()

    def export_csv(self, filepath: str):
        records = self.list_records()
        with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["datetime", "type", "category", "amount", "note"])
            for r in records:
                w.writerow([r.dt, r.rtype, r.category, r.amount, r.note])


class ExpenseApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Student Expense Tracker（個人記帳／收支管理）")
        self.geometry("980x600")
        self.minsize(900, 560)

        self.db = ExpenseDB()

        self._build_ui()
        self.refresh_all()

    def _build_ui(self):
        # --- 上方統計區 ---
        top = ttk.Frame(self, padding=10)
        top.pack(fill="x")

        self.lbl_today = ttk.Label(top, text="今日支出：0", font=("Microsoft JhengHei", 12, "bold"))
        self.lbl_month = ttk.Label(top, text="本月支出：0", font=("Microsoft JhengHei", 12, "bold"))
        self.lbl_left = ttk.Label(top, text="預算剩餘：0", font=("Microsoft JhengHei", 12, "bold"))
        self.lbl_today.pack(side="left", padx=10)
        self.lbl_month.pack(side="left", padx=10)
        self.lbl_left.pack(side="left", padx=10)

        # --- 中間：輸入區 + 設定區 ---
        mid = ttk.Frame(self, padding=(10, 0, 10, 10))
        mid.pack(fill="x")

        input_box = ttk.LabelFrame(mid, text="新增記錄", padding=10)
        input_box.pack(side="left", fill="x", expand=True, padx=(0, 10))

        ttk.Label(input_box, text="類型").grid(row=0, column=0, sticky="w")
        self.var_type = tk.StringVar(value=TYPES[0])
        self.cb_type = ttk.Combobox(input_box, textvariable=self.var_type, values=TYPES, state="readonly", width=12)
        self.cb_type.grid(row=0, column=1, padx=8, pady=4, sticky="w")

        ttk.Label(input_box, text="類別").grid(row=0, column=2, sticky="w")
        self.var_cat = tk.StringVar(value=CATEGORIES[0])
        self.cb_cat = ttk.Combobox(input_box, textvariable=self.var_cat, values=CATEGORIES, state="readonly", width=12)
        self.cb_cat.grid(row=0, column=3, padx=8, pady=4, sticky="w")

        ttk.Label(input_box, text="金額").grid(row=1, column=0, sticky="w")
        self.ent_amount = ttk.Entry(input_box, width=16)
        self.ent_amount.grid(row=1, column=1, padx=8, pady=4, sticky="w")

        ttk.Label(input_box, text="備註").grid(row=1, column=2, sticky="w")
        self.ent_note = ttk.Entry(input_box, width=30)
        self.ent_note.grid(row=1, column=3, padx=8, pady=4, sticky="w")

        self.btn_add = ttk.Button(input_box, text="新增", command=self.on_add)
        self.btn_add.grid(row=0, column=4, rowspan=2, padx=10, sticky="ns")

        input_box.columnconfigure(3, weight=1)

        setting_box = ttk.LabelFrame(mid, text="預算/匯出", padding=10)
        setting_box.pack(side="right", fill="x")

        ttk.Label(setting_box, text="每月預算").grid(row=0, column=0, sticky="w")
        self.ent_budget = ttk.Entry(setting_box, width=16)
        self.ent_budget.grid(row=0, column=1, padx=8, pady=4)

        self.btn_save_budget = ttk.Button(setting_box, text="儲存預算", command=self.on_save_budget)
        self.btn_save_budget.grid(row=1, column=0, columnspan=2, sticky="we", pady=(6, 4))

        self.btn_export = ttk.Button(setting_box, text="匯出 CSV", command=self.on_export_csv)
        self.btn_export.grid(row=2, column=0, columnspan=2, sticky="we")

        # --- 下方：歷史列表 ---
        bottom = ttk.LabelFrame(self, text="歷史紀錄（點選後可刪除）", padding=10)
        bottom.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        cols = ("id", "dt", "type", "category", "amount", "note")
        self.tree = ttk.Treeview(bottom, columns=cols, show="headings", height=12)
        self.tree.heading("id", text="ID")
        self.tree.heading("dt", text="時間")
        self.tree.heading("type", text="類型")
        self.tree.heading("category", text="類別")
        self.tree.heading("amount", text="金額")
        self.tree.heading("note", text="備註")

        self.tree.column("id", width=60, anchor="center")
        self.tree.column("dt", width=160, anchor="center")
        self.tree.column("type", width=80, anchor="center")
        self.tree.column("category", width=90, anchor="center")
        self.tree.column("amount", width=90, anchor="e")
        self.tree.column("note", width=360, anchor="w")

        scrollbar = ttk.Scrollbar(bottom, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)

        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        btn_row = ttk.Frame(self, padding=(10, 0, 10, 10))
        btn_row.pack(fill="x")

        self.btn_delete = ttk.Button(btn_row, text="刪除選取", command=self.on_delete)
        self.btn_refresh = ttk.Button(btn_row, text="重新整理", command=self.refresh_all)
        self.btn_delete.pack(side="left")
        self.btn_refresh.pack(side="left", padx=8)

    def refresh_all(self):
        # 更新統計
        today = self.db.sum_today_spend()
        month = self.db.sum_month_spend()
        budget = self.db.get_budget()
        left = budget - month

        self.lbl_today.config(text=f"今日支出：{today:.0f}")
        self.lbl_month.config(text=f"本月支出：{month:.0f}")
        self.lbl_left.config(text=f"預算剩餘：{left:.0f}")

        # 預算欄位顯示
        self.ent_budget.delete(0, tk.END)
        self.ent_budget.insert(0, f"{budget:.0f}")

        # 更新列表
        for i in self.tree.get_children():
            self.tree.delete(i)

        for r in self.db.list_records():
            self.tree.insert("", "end", values=(r.id, r.dt, r.rtype, r.category, f"{r.amount:.0f}", r.note))

    def on_add(self):
        rtype = self.var_type.get().strip()
        category = self.var_cat.get().strip()
        amount_text = self.ent_amount.get().strip()
        note = self.ent_note.get().strip()

        amt = None
        try:
            amt = float(amount_text)
        except ValueError:
            amt = None

        if rtype not in TYPES:
            messagebox.showwarning("輸入錯誤", "請選擇類型（支出/收入）")
            return
        if category not in CATEGORIES:
            messagebox.showwarning("輸入錯誤", "請選擇類別")
            return
        if amt is None or amt <= 0:
            messagebox.showwarning("輸入錯誤", "金額請輸入大於 0 的數字")
            return

        self.db.add_record(rtype, category, amt, note)
        self.ent_amount.delete(0, tk.END)
        self.ent_note.delete(0, tk.END)
        self.refresh_all()
        messagebox.showinfo("完成", "新增成功")

    def on_delete(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("提醒", "請先選取要刪除的紀錄")
            return

        item = self.tree.item(sel[0])
        rid = int(item["values"][0])

        if messagebox.askyesno("確認刪除", f"確定要刪除 ID={rid} 這筆紀錄嗎？"):
            self.db.delete_record(rid)
            self.refresh_all()

    def on_save_budget(self):
        text = self.ent_budget.get().strip()
        try:
            val = float(text)
        except ValueError:
            messagebox.showwarning("輸入錯誤", "預算請輸入數字（>=0）")
            return
        if val < 0:
            messagebox.showwarning("輸入錯誤", "預算不可為負數")
            return
        self.db.set_budget(val)
        self.refresh_all()
        messagebox.showinfo("完成", "預算已儲存")

    def on_export_csv(self):
        filepath = filedialog.asksaveasfilename(
            title="匯出 CSV",
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv")]
        )
        if not filepath:
            return
        try:
            self.db.export_csv(filepath)
            messagebox.showinfo("完成", f"已匯出：\n{filepath}")
        except Exception as e:
            messagebox.showerror("錯誤", f"匯出失敗：{e}")


if __name__ == "__main__":
    # Windows 使用者建議：確保字型顯示正常
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass

    app = ExpenseApp()
    app.mainloop()
