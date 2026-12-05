"""
Expense Tracker PLUS (single file, no installs).  Run:  python expense_tracker_plus.py

NEW in PLUS:
  * Income tracking + balance (income - expenses) on the dashboard
  * Total monthly limit across all categories + savings goal with progress bars
  * Recurring expenses (rent, subscriptions) added automatically every month
  * Alarm also rings when the TOTAL monthly limit is crossed
Uses the same database file as the earlier versions, so your old data is kept.

ALARM: when a category goes over its monthly budget you get a siren sound,
a flashing red alarm window and a flashing banner on the dashboard.
Reaching 80% gives a softer warning beep. Turn it on/off from the sidebar.

New in this version
  * Colourful gradient sidebar + gradient page banners, emoji icons
  * Two themes: Sunny (bright) and Night (neon), switch any time
  * Colour stat cards, donut chart, colourful bar chart
  * Category "chips" instead of a plain dropdown, live budget hint
  * Budget alert banners on the dashboard
  * Colour-coded history table, CSV export/import, SQLite storage
"""
import calendar
import csv
import os
import sqlite3
import threading
import tkinter as tk
from datetime import date, datetime
from tkinter import filedialog, messagebox, ttk

try:                      # Windows only: real beep sounds
    import winsound
except ImportError:
    winsound = None

DB_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "expenses_bright.db")
CATEGORIES = ["Food", "Transport", "Rent", "Shopping", "Health",
              "Education", "Entertainment", "Bills", "Other"]
ICON = {"Food": "🍔", "Transport": "🚌", "Rent": "🏠", "Shopping": "🛍️", "Health": "💊",
        "Education": "📚", "Entertainment": "🎬", "Bills": "💡", "Other": "📦"}
METHODS = ["Cash", "UPI", "Card", "Net Banking"]
CURRENCY = "Rs "
PALETTE = ["#6366f1", "#10b981", "#f59e0b", "#ef4444", "#06b6d4",
           "#ec4899", "#84cc16", "#8b5cf6", "#f97316"]
CAT_COLOR = {c: PALETTE[i] for i, c in enumerate(CATEGORIES)}
NAV = [("Dashboard", "📊"), ("Add Expense", "➕"), ("Income", "💵"),
       ("History", "🧾"), ("Budgets", "🎯"), ("Recurring", "🔁")]
INCOME_SOURCES = ["Salary", "Pocket money", "Freelance", "Gift", "Other"]

THEMES = {
    "sunny": {"bg": "#f5f3ff", "card": "#ffffff", "fg": "#1e1b4b", "muted": "#6b7280",
              "accent": "#7c3aed", "accent_fg": "#ffffff", "ok": "#059669", "warn": "#d97706",
              "bad": "#e11d48", "line": "#e9d5ff", "entry": "#faf5ff",
              "g1": "#7c3aed", "g2": "#ec4899", "b1": "#6366f1", "b2": "#f43f5e",
              "side_text": "#ffffff", "tint": 0.86,
              "stats": ["#6366f1", "#10b981", "#f59e0b", "#ec4899"]},
    "night": {"bg": "#140b2e", "card": "#221445", "fg": "#f5f3ff", "muted": "#a78bfa",
              "accent": "#f472b6", "accent_fg": "#ffffff", "ok": "#34d399", "warn": "#fbbf24",
              "bad": "#fb7185", "line": "#3b2468", "entry": "#1a0f38",
              "g1": "#4c1d95", "g2": "#be185d", "b1": "#7c3aed", "b2": "#db2777",
              "side_text": "#ffffff", "tint": 0.72,
              "stats": ["#6366f1", "#059669", "#d97706", "#db2777"]},
}


# ============================================================ COLOUR HELPERS
def hex_rgb(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def blend(c1, c2, t):
    """Mix two hex colours. t=0 -> c1, t=1 -> c2."""
    a, b = hex_rgb(c1), hex_rgb(c2)
    return "#%02x%02x%02x" % tuple(int(a[i] * (1 - t) + b[i] * t) for i in range(3))


def gradient(cv, w, h, c1, c2, vertical=True, step=3):
    n = h if vertical else w
    for i in range(0, n, step):
        col = blend(c1, c2, i / max(n - 1, 1))
        if vertical:
            cv.create_rectangle(0, i, w, i + step, fill=col, outline="", tags="bg")
        else:
            cv.create_rectangle(i, 0, i + step, h, fill=col, outline="", tags="bg")


def rounded(cv, x1, y1, x2, y2, r=14, **kw):
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
           x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return cv.create_polygon(pts, smooth=True, **kw)


# ================================================================== DATABASE
class Database:
    def __init__(self, path=DB_FILE):
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS expenses(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                amount REAL NOT NULL CHECK(amount > 0),
                category TEXT NOT NULL,
                spent_on TEXT NOT NULL,
                note TEXT DEFAULT '',
                method TEXT DEFAULT 'Cash');
            CREATE TABLE IF NOT EXISTS budgets(
                category TEXT PRIMARY KEY,
                limit_amt REAL NOT NULL CHECK(limit_amt > 0));
            CREATE TABLE IF NOT EXISTS income(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                amount REAL NOT NULL CHECK(amount > 0),
                source TEXT NOT NULL,
                received_on TEXT NOT NULL,
                note TEXT DEFAULT '');
            CREATE TABLE IF NOT EXISTS settings(
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS recurring(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                amount REAL NOT NULL CHECK(amount > 0),
                category TEXT NOT NULL,
                day_of_month INTEGER NOT NULL CHECK(day_of_month BETWEEN 1 AND 31),
                note TEXT DEFAULT '',
                method TEXT DEFAULT 'Cash',
                start_month TEXT NOT NULL,
                last_run TEXT DEFAULT '');
        """)
        self.conn.commit()

    def add(self, amount, cat, day, note, method):
        with self.conn:
            self.conn.execute("INSERT INTO expenses(amount,category,spent_on,note,method) "
                              "VALUES (?,?,?,?,?)", (amount, cat, day, note, method))

    def update(self, eid, amount, cat, day, note, method):
        with self.conn:
            self.conn.execute("UPDATE expenses SET amount=?,category=?,spent_on=?,note=?,method=? "
                              "WHERE id=?", (amount, cat, day, note, method, eid))

    def delete(self, eid):
        with self.conn:
            self.conn.execute("DELETE FROM expenses WHERE id=?", (eid,))

    def get(self, eid):
        r = self.conn.execute("SELECT * FROM expenses WHERE id=?", (eid,)).fetchone()
        return dict(r) if r else None

    def search(self, month=None, cat=None, text=None):
        sql, p = "SELECT * FROM expenses WHERE 1=1", []
        if month:
            sql += " AND substr(spent_on,1,7)=?"
            p.append(month)
        if cat and cat != "All":
            sql += " AND category=?"
            p.append(cat)
        if text:
            sql += " AND (note LIKE ? OR category LIKE ? OR method LIKE ?)"
            p += [f"%{text}%"] * 3
        sql += " ORDER BY spent_on DESC, id DESC"
        return [dict(r) for r in self.conn.execute(sql, p).fetchall()]

    def by_category(self, month):
        q = ("SELECT category, SUM(amount) t FROM expenses WHERE substr(spent_on,1,7)=? "
             "GROUP BY category ORDER BY t DESC")
        return {r["category"]: r["t"] for r in self.conn.execute(q, (month,)).fetchall()}

    def monthly_totals(self):
        q = ("SELECT substr(spent_on,1,7) m, SUM(amount) t FROM expenses "
             "GROUP BY m ORDER BY m DESC LIMIT 6")
        rows = self.conn.execute(q).fetchall()
        return {r["m"]: r["t"] for r in reversed(rows)}

    def day_total(self, day):
        r = self.conn.execute("SELECT COALESCE(SUM(amount),0) t FROM expenses WHERE spent_on=?",
                              (day,)).fetchone()
        return r["t"]

    def set_budget(self, cat, limit):
        with self.conn:
            self.conn.execute("INSERT INTO budgets VALUES (?,?) ON CONFLICT(category) "
                              "DO UPDATE SET limit_amt=excluded.limit_amt", (cat, limit))

    def del_budget(self, cat):
        with self.conn:
            self.conn.execute("DELETE FROM budgets WHERE category=?", (cat,))

    def budgets(self):
        return {r["category"]: r["limit_amt"] for r in
                self.conn.execute("SELECT * FROM budgets").fetchall()}

    def month_total(self, month):
        r = self.conn.execute("SELECT COALESCE(SUM(amount),0) t FROM expenses "
                              "WHERE substr(spent_on,1,7)=?", (month,)).fetchone()
        return r["t"]

    # ---- income
    def add_income(self, amount, source, day, note):
        with self.conn:
            self.conn.execute("INSERT INTO income(amount,source,received_on,note) VALUES (?,?,?,?)",
                              (amount, source, day, note))

    def delete_income(self, iid):
        with self.conn:
            self.conn.execute("DELETE FROM income WHERE id=?", (iid,))

    def list_income(self, month=None):
        sql, p = "SELECT * FROM income", []
        if month:
            sql += " WHERE substr(received_on,1,7)=?"
            p.append(month)
        sql += " ORDER BY received_on DESC, id DESC"
        return [dict(r) for r in self.conn.execute(sql, p).fetchall()]

    def income_total(self, month):
        r = self.conn.execute("SELECT COALESCE(SUM(amount),0) t FROM income "
                              "WHERE substr(received_on,1,7)=?", (month,)).fetchone()
        return r["t"]

    # ---- settings (total monthly limit, savings goal)
    def get_num(self, key):
        r = self.conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return float(r["value"]) if r else None

    def set_num(self, key, value):
        with self.conn:
            if value is None:
                self.conn.execute("DELETE FROM settings WHERE key=?", (key,))
            else:
                self.conn.execute("INSERT INTO settings VALUES (?,?) ON CONFLICT(key) "
                                  "DO UPDATE SET value=excluded.value", (key, str(value)))

    # ---- recurring expenses
    def add_recurring(self, amount, cat, dom, note, method):
        with self.conn:
            self.conn.execute("INSERT INTO recurring(amount,category,day_of_month,note,method,"
                              "start_month,last_run) VALUES (?,?,?,?,?,?,'')",
                              (amount, cat, dom, note, method, this_month()))

    def list_recurring(self):
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM recurring ORDER BY day_of_month, id").fetchall()]

    def delete_recurring(self, rid):
        with self.conn:
            self.conn.execute("DELETE FROM recurring WHERE id=?", (rid,))

    def run_recurring(self):
        """Create every due recurring expense (also fills months missed while the
        app was closed). Returns how many expenses were added."""
        today, added = date.today(), 0
        for r in self.list_recurring():
            y, m = map(int, (r["last_run"] or r["start_month"]).split("-"))
            if r["last_run"]:                         # continue after the last month done
                y, m = (y + 1, 1) if m == 12 else (y, m + 1)
            while (y, m) <= (today.year, today.month):
                due = date(y, m, min(r["day_of_month"], calendar.monthrange(y, m)[1]))
                if due > today:                       # day not reached yet this month
                    break
                note = ((r["note"] + " ") if r["note"] else "") + "(recurring)"
                self.add(r["amount"], r["category"], due.isoformat(), note[:100], r["method"])
                with self.conn:
                    self.conn.execute("UPDATE recurring SET last_run=? WHERE id=?",
                                      (f"{y:04d}-{m:02d}", r["id"]))
                added += 1
                y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        return added


# ================================================================ VALIDATION
def check_amount(txt):
    try:
        v = round(float(str(txt).replace(",", "").strip()), 2)
    except ValueError:
        raise ValueError("Amount must be a number")
    if v <= 0:
        raise ValueError("Amount must be greater than 0")
    if v > 10_000_000:
        raise ValueError("Amount is too large")
    return v


def check_date(txt):
    try:
        d = datetime.strptime(txt.strip(), "%Y-%m-%d").date()
    except ValueError:
        raise ValueError("Date must be YYYY-MM-DD")
    if d > date.today():
        raise ValueError("Date cannot be in the future")
    return d.isoformat()


def check_month(txt):
    try:
        datetime.strptime(txt.strip(), "%Y-%m")
    except ValueError:
        raise ValueError("Month must be YYYY-MM")
    return txt.strip()


def check_dom(txt):
    try:
        v = int(str(txt).strip())
    except ValueError:
        raise ValueError("Day must be a whole number")
    if not 1 <= v <= 31:
        raise ValueError("Day must be between 1 and 31")
    return v


def this_month():
    return date.today().strftime("%Y-%m")


def money(v):
    return f"{CURRENCY}{v:,.2f}"


def greeting():
    h = datetime.now().hour
    return "Good morning" if h < 12 else "Good afternoon" if h < 18 else "Good evening"


# ===================================================================== APP
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Expense Tracker Plus")
        self.geometry("1240x820")
        self.minsize(1100, 740)
        self.db = Database()
        self.mode = "sunny"
        self.page = "Dashboard"
        self.edit_id = None
        self.alarm_on = True
        self.v_cat = tk.StringVar(value=CATEGORIES[0])
        self.v_cat.trace_add("write", lambda *a: self.update_hint())
        self.recurring_added = self.db.run_recurring()      # add due recurring expenses
        self.build_shell()
        self.show("Dashboard")
        self.after(800, self.startup_check)      # alarm if already over budget

    @property
    def t(self):
        return THEMES[self.mode]

    # ------------------------------------------------------------ shell
    def build_shell(self):
        for w in self.winfo_children():
            w.destroy()
        t = self.t
        self.configure(bg=t["bg"])
        st = ttk.Style(self)
        st.theme_use("clam")
        st.configure("Treeview", background=t["card"], fieldbackground=t["card"],
                     foreground=t["fg"], rowheight=30, borderwidth=0, font=("Segoe UI", 10))
        st.configure("Treeview.Heading", background=t["accent"], foreground="#ffffff",
                     font=("Segoe UI", 10, "bold"), relief="flat", padding=6)
        st.map("Treeview", background=[("selected", t["accent"])],
               foreground=[("selected", "#ffffff")])
        st.map("Treeview.Heading", background=[("active", t["g2"])])
        st.configure("TCombobox", fieldbackground=t["entry"], background=t["line"],
                     foreground=t["fg"], arrowcolor=t["accent"], bordercolor=t["line"])
        st.configure("Vertical.TScrollbar", background=t["line"], troughcolor=t["bg"],
                     arrowcolor=t["accent"])
        self.option_add("*TCombobox*Listbox.background", t["entry"])
        self.option_add("*TCombobox*Listbox.foreground", t["fg"])
        self.option_add("*TCombobox*Listbox.selectBackground", t["accent"])

        self.side = tk.Canvas(self, width=230, highlightthickness=0, bg=t["g1"])
        self.side.pack(side="left", fill="y")
        self.side.bind("<Configure>", lambda e: self.draw_sidebar())
        self.content = tk.Frame(self, bg=t["bg"])
        self.content.pack(side="left", fill="both", expand=True)

    def draw_sidebar(self):
        cv, t = self.side, self.t
        cv.delete("all")
        w, h = 230, max(cv.winfo_height(), 600)
        gradient(cv, w, h, t["g1"], t["g2"], vertical=True)
        cv.create_text(26, 44, anchor="w", text="💸 Expense", fill="#ffffff",
                       font=("Segoe UI", 20, "bold"))
        cv.create_text(26, 74, anchor="w", text="Tracker  •  Plus", fill="#fce7f3",
                       font=("Segoe UI", 11))
        for i, (name, icon) in enumerate(NAV):
            y, tag = 120 + i * 52, f"nav{i}"
            active = name == self.page
            if active:
                rounded(cv, 14, y, w - 14, y + 46, 16, fill="#ffffff", outline="", tags=tag)
            else:
                rounded(cv, 14, y, w - 14, y + 46, 16, fill=blend(t["g1"], t["g2"], y / h),
                        outline="", tags=tag)
            cv.create_text(36, y + 23, anchor="w", text=f"{icon}   {name}", tags=tag,
                           fill=t["accent"] if active else "#ffffff",
                           font=("Segoe UI", 12, "bold" if active else "normal"))
            cv.tag_bind(tag, "<Button-1>", lambda e, n=name: self.show(n))
            cv.tag_bind(tag, "<Enter>", lambda e: cv.config(cursor="hand2"))
            cv.tag_bind(tag, "<Leave>", lambda e: cv.config(cursor=""))
        tools = [("🔔   Alarm: ON" if self.alarm_on else "🔕   Alarm: OFF", self.toggle_alarm),
                 ("⬇️   Export CSV", self.export_csv), ("⬆️   Import CSV", self.import_csv),
                 ("🌙   Night theme" if self.mode == "sunny" else "☀️   Sunny theme",
                  self.toggle_theme)]
        for i, (text, cmd) in enumerate(tools):
            y, tag = h - 214 + i * 44, f"tool{i}"
            cv.create_text(30, y, anchor="w", text=text, fill="#ffffff", tags=tag,
                           font=("Segoe UI", 11))
            cv.tag_bind(tag, "<Button-1>", lambda e, c=cmd: c())
            cv.tag_bind(tag, "<Enter>", lambda e: cv.config(cursor="hand2"))
            cv.tag_bind(tag, "<Leave>", lambda e: cv.config(cursor=""))

    # ------------------------------------------------------------ ALARM
    def toggle_alarm(self):
        self.alarm_on = not self.alarm_on
        self.draw_sidebar()
        if self.alarm_on:
            self.beep([(900, 150)])

    def beep(self, pattern):
        """pattern = list of (frequency_hz, milliseconds). Never blocks the window."""
        if not self.alarm_on:
            return
        if winsound:
            def run():
                for freq, ms in pattern:
                    try:
                        winsound.Beep(freq, ms)
                    except RuntimeError:
                        break
            threading.Thread(target=run, daemon=True).start()
        else:                                   # Mac / Linux fallback: system bell
            for i in range(len(pattern)):
                self.after(i * 280, self.bell)

    def ring_alarm(self, text):
        """Siren + flashing red window. Called when a budget is exceeded."""
        if not self.alarm_on:
            return
        self.beep([(1100, 250), (700, 250)] * 4)
        top = tk.Toplevel(self)
        top.title("Budget alarm")
        top.configure(bg="#dc2626")
        top.transient(self)
        top.attributes("-topmost", True)
        top.resizable(False, False)
        x, y = self.winfo_rootx() + 330, self.winfo_rooty() + 220
        top.geometry(f"460x270+{x}+{y}")
        big = tk.Label(top, text="🚨  BUDGET ALARM  🚨", bg="#dc2626", fg="#ffffff",
                       font=("Segoe UI", 20, "bold"))
        big.pack(pady=(26, 10))
        msg = tk.Label(top, text=text, bg="#dc2626", fg="#ffffff", justify="center",
                       wraplength=410, font=("Segoe UI", 12))
        msg.pack(pady=6)
        tk.Button(top, text="OK, I understand", command=top.destroy, bg="#ffffff", fg="#dc2626",
                  relief="flat", bd=0, padx=22, pady=8, cursor="hand2",
                  font=("Segoe UI", 11, "bold")).pack(pady=18)

        def flash(n=0):
            try:
                col = "#dc2626" if n % 2 == 0 else "#7f1d1d"
                for w in (top, big, msg):
                    w.config(bg=col)
                if n < 14:
                    top.after(280, flash, n + 1)
            except tk.TclError:                 # window was closed
                pass
        flash()

    def check_alarm(self, cat, month):
        """Ring the alarm if the category budget OR the total monthly limit is exceeded
        (soft beep at 80%). Returns "over", "warn" or None."""
        lines, state = [], None
        limit = self.db.budgets().get(cat)
        if limit:
            spent = self.db.by_category(month).get(cat, 0)
            if spent > limit:
                lines.append(f"{ICON[cat]} {cat} is OVER budget!\n"
                             f"Spent {money(spent)} of {money(limit)}  (over by {money(spent - limit)})")
                state = "over"
            elif spent >= 0.8 * limit:
                state = "warn"
        tl = self.db.get_num("total_limit")
        if tl:
            ts = self.db.month_total(month)
            if ts > tl:
                lines.append(f"🌐 TOTAL monthly limit exceeded!\n"
                             f"Spent {money(ts)} of {money(tl)}  (over by {money(ts - tl)})")
                state = "over"
            elif ts >= 0.8 * tl and state != "over":
                state = "warn"
        if state == "over":
            self.ring_alarm("\n\n".join(lines))
        elif state == "warn":
            self.beep([(800, 200), (800, 200)])
        return state

    def startup_check(self):
        n, self.recurring_added = self.recurring_added, 0
        if n:
            messagebox.showinfo("Recurring expenses", f"{n} recurring expense(s) were added automatically 🔁")
        over = [w for w, c in self.alerts() if c == self.t["bad"]]
        if over:
            self.ring_alarm("You are already over budget this month:\n\n" + "\n".join(over))

    def progress_bar(self, cv, pct, colour, h=14):
        """Rounded progress bar that stretches with its canvas."""
        def draw(event=None):
            cv.delete("all")
            w = max(cv.winfo_width(), 100)
            rounded(cv, 0, 1, w, h - 1, 6, fill=self.t["line"], outline="")
            if pct > 0:
                rounded(cv, 0, 1, max(12, min(pct, 100) / 100 * w), h - 1, 6, fill=colour, outline="")
        cv.bind("<Configure>", draw)
        draw()

    def flash_label(self, lbl, colour, n=0):
        try:
            on = n % 2 == 0
            lbl.config(bg=colour if on else blend(colour, self.t["bg"], 0.82),
                       fg="#ffffff" if on else colour)
            if n < 16:
                lbl.after(400, self.flash_label, lbl, colour, n + 1)
        except tk.TclError:
            pass

    def toggle_theme(self):
        self.mode = "night" if self.mode == "sunny" else "sunny"
        self.build_shell()
        self.show(self.page)

    def show(self, name):
        self.page = name
        self.draw_sidebar()
        for w in self.content.winfo_children():
            w.destroy()
        title = "Edit Expense" if (name == "Add Expense" and self.edit_id) else name
        subs = {"Dashboard": f"{greeting()}!  {date.today():%A, %d %B %Y}",
                "Add Expense": "Record where your money went",
                "History": "Search, filter, edit and delete your expenses",
                "Income": "Track money coming in and see what you save",
                "Budgets": "Set monthly limits and a savings goal",
                "Recurring": "Rent, subscriptions and bills - added automatically"}
        self.banner(title, subs[name])
        self.body = tk.Frame(self.content, bg=self.t["bg"])
        self.body.pack(fill="both", expand=True, padx=24, pady=(14, 18))
        {"Dashboard": self.page_dashboard, "Add Expense": self.page_add,
         "Income": self.page_income, "History": self.page_history,
         "Budgets": self.page_budgets, "Recurring": self.page_recurring}[name]()

    def banner(self, title, sub):
        cv = tk.Canvas(self.content, height=96, highlightthickness=0, bg=self.t["bg"])
        cv.pack(fill="x")

        def draw(event=None):
            cv.delete("all")
            w = max(cv.winfo_width(), 900)
            gradient(cv, w, 96, self.t["b1"], self.t["b2"], vertical=False)
            cv.create_text(28, 36, anchor="w", text=title, fill="#ffffff",
                           font=("Segoe UI", 24, "bold"))
            cv.create_text(30, 70, anchor="w", text=sub, fill="#fdf2f8", font=("Segoe UI", 11))
            for i, r in enumerate((60, 38, 20)):         # decorative circles
                cv.create_oval(w - 80 - i * 40 - r, 48 - r, w - 80 - i * 40 + r, 48 + r,
                               outline="#ffffff", width=2, stipple="gray25")
        cv.bind("<Configure>", draw)
        draw()

    # ---------------------------------------------------------- helpers
    def card(self, parent, **kw):
        return tk.Frame(parent, bg=self.t["card"], highlightthickness=1,
                        highlightbackground=self.t["line"], **kw)

    def label(self, parent, text, size=10, bold=False, color=None, bg=None, **kw):
        return tk.Label(parent, text=text, bg=bg or self.t["card"], fg=color or self.t["fg"],
                        font=("Segoe UI", size, "bold" if bold else "normal"), **kw)

    def entry(self, parent, var, width=20):
        return tk.Entry(parent, textvariable=var, width=width, bg=self.t["entry"],
                        fg=self.t["fg"], insertbackground=self.t["fg"], relief="flat",
                        highlightthickness=2, highlightbackground=self.t["line"],
                        highlightcolor=self.t["accent"], font=("Segoe UI", 11))

    def button(self, parent, text, cmd, kind="primary"):
        bg = {"primary": self.t["accent"], "danger": self.t["bad"],
              "plain": self.t["line"], "good": self.t["ok"]}[kind]
        fg = self.t["fg"] if kind == "plain" else "#ffffff"
        hover = blend(bg, "#ffffff", 0.2)
        b = tk.Button(parent, text=text, command=cmd, bg=bg, fg=fg, relief="flat", bd=0,
                      activebackground=hover, activeforeground=fg, cursor="hand2",
                      font=("Segoe UI", 10, "bold"), padx=16, pady=8)
        b.bind("<Enter>", lambda e: b.config(bg=hover))
        b.bind("<Leave>", lambda e: b.config(bg=bg))
        return b

    def alerts(self):
        """Budget alerts for this month: list of (text, colour)."""
        out, spent = [], self.db.by_category(this_month())
        tl, ts = self.db.get_num("total_limit"), self.db.month_total(this_month())
        if tl and ts > tl:
            out.append((f"🌐 TOTAL monthly limit exceeded by {money(ts - tl)}", self.t["bad"]))
        elif tl and ts >= 0.8 * tl:
            out.append((f"🌐 Total spending is {ts * 100 / tl:.0f}% of your monthly limit", self.t["warn"]))
        for cat, limit in self.db.budgets().items():
            s = spent.get(cat, 0)
            if s > limit:
                out.append((f"{ICON[cat]} {cat}: over budget by {money(s - limit)}", self.t["bad"]))
            elif s >= 0.8 * limit:
                out.append((f"{ICON[cat]} {cat}: {s * 100 / limit:.0f}% of budget used", self.t["warn"]))
        return out

    # -------------------------------------------------------- dashboard
    def page_dashboard(self):
        t, month = self.t, this_month()
        by_cat = self.db.by_category(month)
        total = sum(by_cat.values())
        y, m = map(int, month.split("-"))
        days = calendar.monthrange(y, m)[1]
        top = max(by_cat, key=by_cat.get) if by_cat else None
        income = self.db.income_total(month)
        balance = income - total
        stats = [("Spent this month", money(total), "💰", "#6366f1"),
                 ("Income", money(income), "📥", "#059669"),
                 ("Balance", money(balance), "🏦", "#0891b2" if balance >= 0 else "#e11d48"),
                 ("Today", money(self.db.day_total(date.today().isoformat())), "📅", "#f59e0b"),
                 ("Top category", f"{ICON[top]} {top}" if top else "-", "🏆", "#ec4899")]
        row = tk.Frame(self.body, bg=t["bg"])
        row.pack(fill="x")
        for i, (k, v, ic, col) in enumerate(stats):
            c = tk.Frame(row, bg=col, padx=14, pady=12)
            c.grid(row=0, column=i, sticky="nsew", padx=(0, 12 if i < 4 else 0))
            row.columnconfigure(i, weight=1, uniform="stat")
            tk.Label(c, text=ic, bg=col, fg="#ffffff", font=("Segoe UI", 18)).pack(side="right")
            tk.Label(c, text=k, bg=col, fg=blend(col, "#ffffff", 0.75),
                     font=("Segoe UI", 10)).pack(anchor="w")
            tk.Label(c, text=v, bg=col, fg="#ffffff",
                     font=("Segoe UI", 14, "bold")).pack(anchor="w")

        goal, tl = self.db.get_num("savings_goal"), self.db.get_num("total_limit")
        if goal or tl:
            hc = self.card(self.body, padx=16, pady=8)
            hc.pack(fill="x", pady=(10, 0))
            hc.columnconfigure((0, 1), weight=1, uniform="health")
            items = [("🌐 Overall limit", total, tl, False),
                     ("🐷 Savings goal", max(0, balance), goal, True)]
            for i, (title, val, lim, is_goal) in enumerate(items):
                if not lim:
                    continue
                pct = val * 100 / lim
                if is_goal:
                    colour = t["ok"] if pct >= 100 else t["accent"]
                else:
                    colour = t["bad"] if pct > 100 else t["warn"] if pct >= 80 else t["ok"]
                cell = tk.Frame(hc, bg=t["card"])
                cell.grid(row=0, column=i, sticky="we", padx=8)
                self.label(cell, f"{title}:  {money(val)} / {money(lim)}  ({pct:.0f}%)", 10, True).pack(anchor="w")
                cv = tk.Canvas(cell, height=14, bg=t["card"], highlightthickness=0)
                cv.pack(fill="x", pady=(4, 0))
                self.progress_bar(cv, pct, colour)

        for text, colour in self.alerts()[:3]:
            lbl = tk.Label(self.body, text="  ⚠  " + text, anchor="w", bg=blend(colour, t["bg"], 0.82),
                           fg=colour, font=("Segoe UI", 10, "bold"), pady=6)
            lbl.pack(fill="x", pady=(8, 0))
            if colour == t["bad"]:                  # over budget -> flashing banner
                self.flash_label(lbl, colour)

        mid = tk.Frame(self.body, bg=t["bg"])
        mid.pack(fill="both", expand=True, pady=14)
        mid.columnconfigure((0, 1), weight=1)
        c1, c2 = self.card(mid, padx=12, pady=10), self.card(mid, padx=12, pady=10)
        c1.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        c2.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        self.label(c1, "🍩  Spending by category", 12, True).pack(anchor="w")
        self.label(c2, "📊  Last 6 months", 12, True).pack(anchor="w")
        pie = tk.Canvas(c1, height=230, bg=t["card"], highlightthickness=0)
        pie.pack(fill="both", expand=True)
        bar = tk.Canvas(c2, height=230, bg=t["card"], highlightthickness=0)
        bar.pack(fill="both", expand=True)
        self.draw_pie(pie, by_cat)
        self.draw_bars(bar, self.db.monthly_totals())

        rec = self.card(self.body, padx=14, pady=8)
        rec.pack(fill="x")
        self.label(rec, "🕒  Recent expenses", 12, True).pack(anchor="w")
        recent = self.db.search()[:2]
        if not recent:
            self.label(rec, "Nothing yet - add your first expense!", color=t["muted"]).pack(anchor="w", pady=4)
        for r in recent:
            line = tk.Frame(rec, bg=t["card"])
            line.pack(fill="x", pady=2)
            col = CAT_COLOR[r["category"]]
            tk.Label(line, text=f" {ICON[r['category']]} {r['category']} ", bg=blend(col, t["card"], t["tint"]),
                     fg=col, font=("Segoe UI", 10, "bold")).pack(side="left")
            self.label(line, r["spent_on"], 10, color=t["muted"]).pack(side="left", padx=10)
            self.label(line, money(r["amount"]), 11, True).pack(side="right")
            self.label(line, r["note"][:34], 10, color=t["muted"]).pack(side="right", padx=14)

    def draw_pie(self, cv, data):
        t = self.t
        if not data:
            cv.create_text(200, 110, text="No data for this month yet 🌱", fill=t["muted"],
                           font=("Segoe UI", 12))
            return
        total, start = sum(data.values()), 90
        box = (20, 15, 215, 210)
        if len(data) == 1:
            cv.create_oval(*box, fill=CAT_COLOR[next(iter(data))], outline="")
        else:
            for cat, val in data.items():
                ext = -val / total * 360
                cv.create_arc(*box, start=start, extent=ext, fill=CAT_COLOR[cat],
                              outline=t["card"], width=3)
                start += ext
        cv.create_oval(65, 60, 170, 165, fill=t["card"], outline="")
        cv.create_text(117, 105, text=f"{CURRENCY}{total:,.0f}", fill=t["fg"],
                       font=("Segoe UI", 12, "bold"))
        for i, (cat, val) in enumerate(list(data.items())[:7]):
            yy = 20 + i * 28
            rounded(cv, 245, yy, 262, yy + 16, 5, fill=CAT_COLOR[cat], outline="")
            cv.create_text(272, yy + 8, anchor="w", fill=t["fg"], font=("Segoe UI", 10),
                           text=f"{ICON[cat]} {cat}  {val * 100 / total:.0f}%")

    def draw_bars(self, cv, data):
        t = self.t
        if not data:
            cv.create_text(200, 110, text="No data yet 🌱", fill=t["muted"], font=("Segoe UI", 12))
            return
        top, n = max(data.values()), len(data)
        left, base, h, width = 20, 195, 150, 400
        slot = width / n
        for i, (mon, val) in enumerate(data.items()):
            bh = max(4, val / top * h)
            x0, x1 = left + i * slot + slot * 0.16, left + i * slot + slot * 0.84
            rounded(cv, x0, base - bh, x1, base, 8, fill=PALETTE[i % len(PALETTE)], outline="")
            cv.create_text((x0 + x1) / 2, base - bh - 10, text=f"{val:,.0f}", fill=t["fg"],
                           font=("Segoe UI", 9, "bold"))
            cv.create_text((x0 + x1) / 2, base + 14, text=mon[2:], fill=t["muted"],
                           font=("Segoe UI", 9))
        cv.create_line(left, base, left + width, base, fill=t["line"], width=2)

    # ---------------------------------------------------------- add/edit
    def page_add(self):
        t = self.t
        editing = self.db.get(self.edit_id) if self.edit_id else None
        if editing:
            self.v_cat.set(editing["category"])
        self.v_amt = tk.StringVar(value=str(editing["amount"]) if editing else "")
        self.v_day = tk.StringVar(value=editing["spent_on"] if editing else date.today().isoformat())
        self.v_note = tk.StringVar(value=editing["note"] if editing else "")
        self.v_method = tk.StringVar(value=editing["method"] if editing else METHODS[0])

        wrap = tk.Frame(self.body, bg=t["bg"])
        wrap.pack(fill="both", expand=True)
        form = self.card(wrap, padx=26, pady=20)
        form.pack(side="left", anchor="n")
        self.label(form, "💵  Amount (Rs)", 10, True, t["muted"]).grid(row=0, column=0, sticky="w")
        self.entry(form, self.v_amt, 30).grid(row=1, column=0, sticky="we", ipady=5, pady=(2, 12))

        self.label(form, "🏷️  Category", 10, True, t["muted"]).grid(row=2, column=0, sticky="w")
        chips = tk.Frame(form, bg=t["card"])
        chips.grid(row=3, column=0, sticky="w", pady=(4, 12))
        self.chip_btns = {}
        for i, cat in enumerate(CATEGORIES):
            b = tk.Label(chips, text=f"{ICON[cat]} {cat}", cursor="hand2", padx=10, pady=6,
                         font=("Segoe UI", 10, "bold"), width=14)
            b.grid(row=i // 3, column=i % 3, padx=3, pady=3)
            b.bind("<Button-1>", lambda e, c=cat: self.v_cat.set(c))
            self.chip_btns[cat] = b
        self.refresh_chips()

        self.label(form, "📅  Date (YYYY-MM-DD)", 10, True, t["muted"]).grid(row=4, column=0, sticky="w")
        self.entry(form, self.v_day, 30).grid(row=5, column=0, sticky="we", ipady=5, pady=(2, 12))
        self.label(form, "💳  Payment method", 10, True, t["muted"]).grid(row=6, column=0, sticky="w")
        ttk.Combobox(form, textvariable=self.v_method, values=METHODS, state="readonly",
                     font=("Segoe UI", 11)).grid(row=7, column=0, sticky="we", pady=(2, 12))
        self.label(form, "📝  Note", 10, True, t["muted"]).grid(row=8, column=0, sticky="w")
        self.entry(form, self.v_note, 30).grid(row=9, column=0, sticky="we", ipady=5, pady=(2, 16))
        btns = tk.Frame(form, bg=t["card"])
        btns.grid(row=10, column=0, sticky="w")
        self.button(btns, "💾  Save changes" if editing else "✅  Add expense",
                    self.save_expense, "good").pack(side="left")
        self.button(btns, "Cancel" if editing else "Clear", self.cancel_edit,
                    "plain").pack(side="left", padx=10)

        side = self.card(wrap, padx=22, pady=20)
        side.pack(side="left", anchor="n", padx=18, fill="y")
        self.label(side, "🎯  Budget check", 13, True).pack(anchor="w")
        self.hint = tk.Label(side, bg=t["card"], fg=t["fg"], justify="left", anchor="w",
                             font=("Segoe UI", 11), wraplength=280)
        self.hint.pack(anchor="w", pady=10)
        self.msg = tk.Label(side, text="", bg=t["card"], fg=t["ok"], justify="left",
                            wraplength=280, font=("Segoe UI", 11, "bold"))
        self.msg.pack(anchor="w", pady=8)
        if editing:
            self.msg.config(text=f"✏️ Editing expense #{self.edit_id}", fg=t["accent"])
        self.update_hint()

    def refresh_chips(self):
        for cat, b in getattr(self, "chip_btns", {}).items():
            try:
                col = CAT_COLOR[cat]
                if cat == self.v_cat.get():
                    b.config(bg=col, fg="#ffffff")
                else:
                    b.config(bg=blend(col, self.t["card"], self.t["tint"]), fg=col)
            except tk.TclError:
                pass

    def update_hint(self):
        self.refresh_chips()
        try:
            cat = self.v_cat.get()
            limit = self.db.budgets().get(cat)
            spent = self.db.by_category(this_month()).get(cat, 0)
            if not limit:
                text = f"{ICON[cat]} {cat}\nNo budget set.\nSpent this month: {money(spent)}"
                colour = self.t["muted"]
            else:
                left = limit - spent
                colour = self.t["bad"] if left < 0 else self.t["warn"] if spent >= .8 * limit else self.t["ok"]
                text = (f"{ICON[cat]} {cat}\nSpent: {money(spent)} of {money(limit)}\n"
                        + (f"Left: {money(left)}" if left >= 0 else f"Over by {money(-left)}"))
            self.hint.config(text=text, fg=colour)
        except (tk.TclError, AttributeError):
            pass

    def save_expense(self):
        try:
            amt = check_amount(self.v_amt.get())
            day = check_date(self.v_day.get())
        except ValueError as exc:
            self.msg.config(text=f"❌ {exc}", fg=self.t["bad"])
            return
        cat, note, method = self.v_cat.get(), self.v_note.get().strip()[:100], self.v_method.get()
        if self.edit_id:
            self.db.update(self.edit_id, amt, cat, day, note, method)
            self.edit_id = None
            self.show("History")
            self.check_alarm(cat, day[:7])
            return
        self.db.add(amt, cat, day, note, method)
        self.v_amt.set("")
        self.v_note.set("")
        self.update_hint()
        state = self.check_alarm(cat, day[:7])
        if state == "over":
            self.msg.config(text="🚨 Added - but you are OVER budget!", fg=self.t["bad"])
        elif state == "warn":
            self.msg.config(text="✅ Added.\n⚠ 80% of this budget is used.", fg=self.t["warn"])
        else:
            self.msg.config(text="✅ Expense added!", fg=self.t["ok"])

    def cancel_edit(self):
        self.edit_id = None
        self.show("Add Expense")

    # ----------------------------------------------------------- history
    def page_history(self):
        t = self.t
        bar = self.card(self.body, padx=12, pady=10)
        bar.pack(fill="x", pady=(0, 10))
        self.f_month, self.f_cat, self.f_text = (tk.StringVar(value=this_month()),
                                                 tk.StringVar(value="All"), tk.StringVar())
        self.label(bar, "Month").pack(side="left")
        self.entry(bar, self.f_month, 9).pack(side="left", padx=6, ipady=3)
        ttk.Combobox(bar, textvariable=self.f_cat, values=["All"] + CATEGORIES,
                     state="readonly", width=12).pack(side="left", padx=6)
        self.label(bar, "🔍").pack(side="left", padx=(10, 0))
        e = self.entry(bar, self.f_text, 16)
        e.pack(side="left", padx=6, ipady=3)
        e.bind("<Return>", lambda ev: self.refresh_history())
        self.button(bar, "Apply", self.refresh_history).pack(side="left", padx=4)
        self.button(bar, "All time", lambda: (self.f_month.set(""), self.refresh_history()),
                    "plain").pack(side="left")
        self.total_lbl = tk.Label(bar, bg=t["card"], fg=t["accent"], font=("Segoe UI", 12, "bold"))
        self.total_lbl.pack(side="right")

        cols = ("id", "date", "category", "amount", "method", "note")
        wrap = tk.Frame(self.body, bg=t["bg"])
        wrap.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(wrap, columns=cols, show="headings")
        for c, w in zip(cols, (50, 100, 140, 110, 110, 300)):
            self.tree.heading(c, text=c.title())
            self.tree.column(c, width=w, anchor="w" if c == "note" else "center")
        for cat in CATEGORIES:
            self.tree.tag_configure(cat, background=blend(CAT_COLOR[cat], t["card"], t["tint"]))
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", lambda ev: self.edit_selected())
        act = tk.Frame(self.body, bg=t["bg"])
        act.pack(fill="x", pady=(10, 0))
        self.button(act, "✏️  Edit selected", self.edit_selected).pack(side="left")
        self.button(act, "🗑️  Delete selected", self.delete_selected, "danger").pack(side="left", padx=8)
        self.refresh_history()

    def refresh_history(self):
        month = self.f_month.get().strip()
        try:
            month = check_month(month) if month else None
        except ValueError as exc:
            messagebox.showerror("Filter", str(exc))
            return
        rows = self.db.search(month, self.f_cat.get(), self.f_text.get().strip() or None)
        self.tree.delete(*self.tree.get_children())
        for r in rows:
            self.tree.insert("", "end", tags=(r["category"],),
                             values=(r["id"], r["spent_on"], f"{ICON[r['category']]} {r['category']}",
                                     f"{r['amount']:.2f}", r["method"], r["note"]))
        self.total_lbl.config(text=f"{len(rows)} items   |   {money(sum(r['amount'] for r in rows))}")

    def selected(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Select", "Please select a row first.")
            return None
        return int(self.tree.item(sel[0], "values")[0])

    def edit_selected(self):
        eid = self.selected()
        if eid is not None:
            self.edit_id = eid
            self.show("Add Expense")

    def delete_selected(self):
        eid = self.selected()
        if eid is not None and messagebox.askyesno("Delete", f"Delete expense #{eid}?"):
            self.db.delete(eid)
            self.refresh_history()

    # ----------------------------------------------------------- budgets
    # ------------------------------------------------------------ income
    def page_income(self):
        t = self.t
        wrap = tk.Frame(self.body, bg=t["bg"])
        wrap.pack(fill="both", expand=True)
        form = self.card(wrap, padx=24, pady=18)
        form.pack(side="left", anchor="n")
        self.i_amt, self.i_src = tk.StringVar(), tk.StringVar(value=INCOME_SOURCES[0])
        self.i_day, self.i_note = tk.StringVar(value=date.today().isoformat()), tk.StringVar()
        self.label(form, "💵  Amount (Rs)", 10, True, t["muted"]).grid(row=0, column=0, sticky="w")
        self.entry(form, self.i_amt, 28).grid(row=1, column=0, sticky="we", ipady=5, pady=(2, 12))
        self.label(form, "🏷️  Source", 10, True, t["muted"]).grid(row=2, column=0, sticky="w")
        ttk.Combobox(form, textvariable=self.i_src, values=INCOME_SOURCES, state="readonly",
                     font=("Segoe UI", 11)).grid(row=3, column=0, sticky="we", pady=(2, 12))
        self.label(form, "📅  Date (YYYY-MM-DD)", 10, True, t["muted"]).grid(row=4, column=0, sticky="w")
        self.entry(form, self.i_day, 28).grid(row=5, column=0, sticky="we", ipady=5, pady=(2, 12))
        self.label(form, "📝  Note", 10, True, t["muted"]).grid(row=6, column=0, sticky="w")
        self.entry(form, self.i_note, 28).grid(row=7, column=0, sticky="we", ipady=5, pady=(2, 16))
        self.button(form, "✅  Add income", self.save_income, "good").grid(row=8, column=0, sticky="w")
        self.i_msg = tk.Label(form, text="", bg=t["card"], fg=t["ok"], font=("Segoe UI", 10, "bold"),
                              wraplength=260, justify="left")
        self.i_msg.grid(row=9, column=0, sticky="w", pady=(10, 0))

        right = tk.Frame(wrap, bg=t["bg"])
        right.pack(side="left", fill="both", expand=True, padx=(18, 0))
        bar = self.card(right, padx=12, pady=8)
        bar.pack(fill="x")
        self.i_month = tk.StringVar(value=this_month())
        self.label(bar, "Month").pack(side="left")
        self.entry(bar, self.i_month, 9).pack(side="left", padx=6, ipady=3)
        self.button(bar, "Apply", self.refresh_income).pack(side="left", padx=4)
        self.button(bar, "All time", lambda: (self.i_month.set(""), self.refresh_income()),
                    "plain").pack(side="left")
        self.i_total = tk.Label(bar, bg=t["card"], fg=t["ok"], font=("Segoe UI", 12, "bold"))
        self.i_total.pack(side="right")
        cols = ("id", "date", "source", "amount", "note")
        box = tk.Frame(right, bg=t["bg"])
        box.pack(fill="both", expand=True, pady=10)
        self.inc_tree = ttk.Treeview(box, columns=cols, show="headings")
        for c, w in zip(cols, (50, 100, 130, 110, 240)):
            self.inc_tree.heading(c, text=c.title())
            self.inc_tree.column(c, width=w, anchor="w" if c == "note" else "center")
        self.inc_tree.tag_configure("inc", background=blend("#10b981", t["card"], t["tint"]))
        sb = ttk.Scrollbar(box, orient="vertical", command=self.inc_tree.yview)
        self.inc_tree.configure(yscrollcommand=sb.set)
        self.inc_tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.button(right, "🗑️  Delete selected", self.delete_income, "danger").pack(anchor="w")
        self.refresh_income()

    def save_income(self):
        try:
            amt, day = check_amount(self.i_amt.get()), check_date(self.i_day.get())
        except ValueError as exc:
            self.i_msg.config(text=f"❌ {exc}", fg=self.t["bad"])
            return
        self.db.add_income(amt, self.i_src.get(), day, self.i_note.get().strip()[:100])
        self.show("Income")
        self.i_msg.config(text="✅ Income added!", fg=self.t["ok"])

    def refresh_income(self):
        month = self.i_month.get().strip()
        try:
            month = check_month(month) if month else None
        except ValueError as exc:
            messagebox.showerror("Filter", str(exc))
            return
        rows = self.db.list_income(month)
        self.inc_tree.delete(*self.inc_tree.get_children())
        for r in rows:
            self.inc_tree.insert("", "end", tags=("inc",), values=(
                r["id"], r["received_on"], r["source"], f"{r['amount']:.2f}", r["note"]))
        self.i_total.config(text=f"{len(rows)} items   |   {money(sum(r['amount'] for r in rows))}")

    def delete_income(self):
        sel = self.inc_tree.selection()
        if not sel:
            messagebox.showinfo("Select", "Please select a row first.")
            return
        iid = int(self.inc_tree.item(sel[0], "values")[0])
        if messagebox.askyesno("Delete", f"Delete income #{iid}?"):
            self.db.delete_income(iid)
            self.refresh_income()

    # ---------------------------------------------------------- recurring
    def page_recurring(self):
        t = self.t
        wrap = tk.Frame(self.body, bg=t["bg"])
        wrap.pack(fill="both", expand=True)
        form = self.card(wrap, padx=24, pady=18)
        form.pack(side="left", anchor="n")
        self.r_amt, self.r_cat = tk.StringVar(), tk.StringVar(value="Rent")
        self.r_day, self.r_method = tk.StringVar(value="1"), tk.StringVar(value=METHODS[0])
        self.r_note = tk.StringVar()
        self.label(form, "💵  Amount (Rs)", 10, True, t["muted"]).grid(row=0, column=0, sticky="w")
        self.entry(form, self.r_amt, 28).grid(row=1, column=0, sticky="we", ipady=5, pady=(2, 10))
        self.label(form, "🏷️  Category", 10, True, t["muted"]).grid(row=2, column=0, sticky="w")
        ttk.Combobox(form, textvariable=self.r_cat, values=CATEGORIES, state="readonly",
                     font=("Segoe UI", 11)).grid(row=3, column=0, sticky="we", pady=(2, 10))
        self.label(form, "📆  Day of every month (1-31)", 10, True, t["muted"]).grid(row=4, column=0, sticky="w")
        ttk.Spinbox(form, from_=1, to=31, textvariable=self.r_day, width=8,
                    font=("Segoe UI", 11)).grid(row=5, column=0, sticky="w", pady=(2, 10))
        self.label(form, "💳  Payment method", 10, True, t["muted"]).grid(row=6, column=0, sticky="w")
        ttk.Combobox(form, textvariable=self.r_method, values=METHODS, state="readonly",
                     font=("Segoe UI", 11)).grid(row=7, column=0, sticky="we", pady=(2, 10))
        self.label(form, "📝  Note (e.g. Netflix, Hostel rent)", 10, True, t["muted"]).grid(row=8, column=0, sticky="w")
        self.entry(form, self.r_note, 28).grid(row=9, column=0, sticky="we", ipady=5, pady=(2, 14))
        self.button(form, "🔁  Add recurring", self.save_recurring, "good").grid(row=10, column=0, sticky="w")
        self.r_msg = tk.Label(form, text="", bg=t["card"], fg=t["ok"], font=("Segoe UI", 10, "bold"),
                              wraplength=260, justify="left")
        self.r_msg.grid(row=11, column=0, sticky="w", pady=(10, 0))

        right = tk.Frame(wrap, bg=t["bg"])
        right.pack(side="left", fill="both", expand=True, padx=(18, 0))
        tip = self.card(right, padx=14, pady=8)
        tip.pack(fill="x")
        self.label(tip, "ℹ️  These are added automatically on the chosen day each month. Months missed "
                        "while the app was closed are filled in when you open it.", 10, color=t["muted"],
                   wraplength=560, justify="left").pack(anchor="w")
        cols = ("id", "category", "amount", "day", "method", "note", "last_added")
        box = tk.Frame(right, bg=t["bg"])
        box.pack(fill="both", expand=True, pady=10)
        self.rec_tree = ttk.Treeview(box, columns=cols, show="headings")
        for c, w in zip(cols, (45, 130, 100, 70, 100, 170, 90)):
            self.rec_tree.heading(c, text=c.replace("_", " ").title())
            self.rec_tree.column(c, width=w, anchor="w" if c == "note" else "center")
        for cat in CATEGORIES:
            self.rec_tree.tag_configure(cat, background=blend(CAT_COLOR[cat], t["card"], t["tint"]))
        sb = ttk.Scrollbar(box, orient="vertical", command=self.rec_tree.yview)
        self.rec_tree.configure(yscrollcommand=sb.set)
        self.rec_tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        for r in self.db.list_recurring():
            self.rec_tree.insert("", "end", tags=(r["category"],), values=(
                r["id"], f"{ICON[r['category']]} {r['category']}", f"{r['amount']:.2f}",
                f"day {r['day_of_month']}", r["method"], r["note"], r["last_run"] or "-"))
        self.button(right, "🗑️  Delete selected", self.delete_recurring, "danger").pack(anchor="w")

    def save_recurring(self):
        try:
            amt, dom = check_amount(self.r_amt.get()), check_dom(self.r_day.get())
        except ValueError as exc:
            self.r_msg.config(text=f"❌ {exc}", fg=self.t["bad"])
            return
        cat = self.r_cat.get()
        self.db.add_recurring(amt, cat, dom, self.r_note.get().strip()[:80], self.r_method.get())
        added = self.db.run_recurring()
        self.show("Recurring")
        self.r_msg.config(text=f"✅ Saved. {added} expense(s) added right now." if added
                          else "✅ Saved. It will be added on the chosen day.", fg=self.t["ok"])
        if added:
            self.check_alarm(cat, this_month())

    def delete_recurring(self):
        sel = self.rec_tree.selection()
        if not sel:
            messagebox.showinfo("Select", "Please select a row first.")
            return
        rid = int(self.rec_tree.item(sel[0], "values")[0])
        if messagebox.askyesno("Delete", "Stop this recurring expense?\n(Past expenses stay in History.)"):
            self.db.delete_recurring(rid)
            self.show("Recurring")

    # ----------------------------------------------------------- budgets
    def _num_text(self, key):
        v = self.db.get_num(key)
        return "" if v is None else (str(int(v)) if v == int(v) else str(v))

    def page_budgets(self):
        t = self.t
        top = self.card(self.body, padx=18, pady=10)
        top.pack(fill="x")
        self.o_limit, self.o_goal = (tk.StringVar(value=self._num_text("total_limit")),
                                     tk.StringVar(value=self._num_text("savings_goal")))
        self.label(top, "🌐 Total monthly limit (Rs)").pack(side="left")
        self.entry(top, self.o_limit, 11).pack(side="left", padx=8, ipady=3)
        self.label(top, "🐷 Savings goal (Rs)").pack(side="left", padx=(14, 0))
        self.entry(top, self.o_goal, 11).pack(side="left", padx=8, ipady=3)
        self.button(top, "Save overall", self.save_overall).pack(side="left", padx=4)
        self.button(top, "Clear", self.clear_overall, "plain").pack(side="left")

        form = self.card(self.body, padx=18, pady=10)
        form.pack(fill="x", pady=(10, 0))
        self.b_cat, self.b_lim = tk.StringVar(value=CATEGORIES[0]), tk.StringVar()
        self.label(form, "Category").pack(side="left")
        ttk.Combobox(form, textvariable=self.b_cat, values=CATEGORIES, state="readonly",
                     width=14).pack(side="left", padx=8)
        self.label(form, "Monthly limit (Rs)").pack(side="left", padx=(12, 0))
        self.entry(form, self.b_lim, 12).pack(side="left", padx=8, ipady=3)
        self.button(form, "🎯  Set budget", self.save_budget).pack(side="left", padx=4)
        self.button(form, "Remove", self.remove_budget, "plain").pack(side="left")
        self.b_msg = tk.Label(self.body, text="", bg=t["bg"], fg=t["bad"], font=("Segoe UI", 10, "bold"))
        self.b_msg.pack(anchor="w", pady=4)

        lst = self.card(self.body, padx=20, pady=12)
        lst.pack(fill="both", expand=True)
        self.label(lst, f"📆  Status for {this_month()}", 13, True).pack(anchor="w", pady=(0, 6))
        budgets, spent = self.db.budgets(), self.db.by_category(this_month())
        total, tl = sum(spent.values()), self.db.get_num("total_limit")
        goal = self.db.get_num("savings_goal")
        saved = max(0, self.db.income_total(this_month()) - total)
        rows = []
        if tl:
            rows.append(("🌐 Overall", total, tl, False))
        if goal:
            rows.append(("🐷 Savings", saved, goal, True))
        rows += [(f"{ICON[c]} {c}", spent.get(c, 0), lim, False) for c, lim in sorted(budgets.items())]
        if not rows:
            self.label(lst, "No budgets yet - set one above 👆", color=t["muted"]).pack(anchor="w")
        for name, s, limit, is_goal in rows:
            pct = s * 100 / limit
            if is_goal:
                colour = t["ok"] if pct >= 100 else t["accent"]
                state = "GOAL REACHED" if pct >= 100 else "SAVING"
            else:
                colour = t["bad"] if s > limit else t["warn"] if pct >= 80 else t["ok"]
                state = "OVER" if s > limit else "WARNING" if pct >= 80 else "ON TRACK"
            row = tk.Frame(lst, bg=t["card"])
            row.pack(fill="x", pady=4)
            self.label(row, name, 11, True, width=15, anchor="w").pack(side="left")
            cv = tk.Canvas(row, height=20, width=400, bg=t["card"], highlightthickness=0)
            cv.pack(side="left", padx=10)
            rounded(cv, 0, 2, 400, 18, 8, fill=t["line"], outline="")
            if s > 0:
                rounded(cv, 0, 2, max(16, min(pct, 100) / 100 * 400), 18, 8, fill=colour, outline="")
            self.label(row, f"{money(s)} / {money(limit)}", 10).pack(side="left", padx=6)
            tk.Label(row, text=f" {state} {pct:.0f}% ", bg=blend(colour, t["card"], .8), fg=colour,
                     font=("Segoe UI", 9, "bold")).pack(side="left", padx=6)

    def save_overall(self):
        try:
            vals = {k: (check_amount(v.get()) if v.get().strip() else None)
                    for k, v in (("total_limit", self.o_limit), ("savings_goal", self.o_goal))}
        except ValueError as exc:
            self.b_msg.config(text=f"❌ {exc}")
            return
        for key, val in vals.items():
            self.db.set_num(key, val)
        self.show("Budgets")
        self.check_alarm("", this_month())

    def clear_overall(self):
        self.db.set_num("total_limit", None)
        self.db.set_num("savings_goal", None)
        self.show("Budgets")

    def save_budget(self):
        try:
            self.db.set_budget(self.b_cat.get(), check_amount(self.b_lim.get()))
        except ValueError as exc:
            self.b_msg.config(text=f"❌ {exc}")
            return
        self.show("Budgets")
        self.check_alarm(self.b_cat.get(), this_month())

    def remove_budget(self):
        self.db.del_budget(self.b_cat.get())
        self.show("Budgets")

    # -------------------------------------------------------- csv in/out
    def export_csv(self):
        rows = self.db.search()
        if not rows:
            messagebox.showinfo("Export", "No expenses to export.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="expenses.csv",
                                            filetypes=[("CSV", "*.csv")])
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=["spent_on", "category", "amount", "method", "note"],
                                   extrasaction="ignore")
                w.writeheader()
                w.writerows(rows)
            messagebox.showinfo("Export", f"Exported {len(rows)} expenses 🎉")
        except OSError as exc:
            messagebox.showerror("Export", str(exc))

    def import_csv(self):
        path = filedialog.askopenfilename(filetypes=[("CSV", "*.csv")])
        if not path:
            return
        added, errors = 0, []
        try:
            with open(path, newline="", encoding="utf-8") as f:
                for n, r in enumerate(csv.DictReader(f), start=2):
                    try:
                        cat = r["category"].strip().title()
                        if cat not in CATEGORIES:
                            raise ValueError("Unknown category")
                        self.db.add(check_amount(r["amount"]), cat, check_date(r["spent_on"]),
                                    (r.get("note") or "")[:100], r.get("method") or "Cash")
                        added += 1
                    except (ValueError, KeyError) as exc:
                        errors.append(f"Line {n}: {exc}")
        except OSError as exc:
            messagebox.showerror("Import", str(exc))
            return
        extra = ("\n\nSkipped:\n" + "\n".join(errors[:8])) if errors else ""
        messagebox.showinfo("Import", f"Imported {added} expenses.{extra}")
        self.show(self.page)


if __name__ == "__main__":
    App().mainloop()
