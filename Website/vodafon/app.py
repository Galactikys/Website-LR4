"""
ВодаФон – WSGI-приложение картотеки
Цель: взаимодействие Python-приложений с базами данных (SQLite)
"""

import os, re, sqlite3, hashlib, urllib.parse, json
from pathlib import Path

BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
TMPL_DIR = BASE_DIR / "app" / "templates"
STAT_DIR = BASE_DIR / "app" / "static"
DB_PATH  = DATA_DIR / "vodafon.db"
DATA_DIR.mkdir(exist_ok=True)


# ─── БД ──────────────────────────────────────────────────────────────────────
def get_db():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    with get_db() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS workers (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            login         TEXT    NOT NULL UNIQUE,
            password_hash TEXT    NOT NULL,
            name          TEXT    NOT NULL,
            patronymic    TEXT    NOT NULL,
            surname       TEXT    NOT NULL,
            worker_code   TEXT    NOT NULL UNIQUE,
            email         TEXT    NOT NULL DEFAULT '',
            phone         TEXT    NOT NULL DEFAULT '',
            gender        TEXT    NOT NULL DEFAULT '',
            is_admin      INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS tariffs (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            name           TEXT    NOT NULL,
            price          REAL    NOT NULL,
            calls_min      INTEGER NOT NULL,
            sms_count      INTEGER NOT NULL,
            internet_limit INTEGER NOT NULL DEFAULT 1,
            traffic_gb     REAL    NOT NULL
        );
        CREATE TABLE IF NOT EXISTS users (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            surname      TEXT    NOT NULL,
            name         TEXT    NOT NULL,
            patronymic   TEXT    NOT NULL,
            phone        TEXT    NOT NULL UNIQUE,
            region       TEXT    NOT NULL,
            tariff_id    INTEGER REFERENCES tariffs(id) ON DELETE SET NULL
        );
        CREATE TABLE IF NOT EXISTS requests (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            purpose      TEXT    NOT NULL,
            status       TEXT    NOT NULL DEFAULT 'На рассмотрении',
            new_value    TEXT,
            old_value    TEXT
        );
        """)
        # Миграция: добавляем новые колонки если их нет
        cols = {r[1] for r in conn.execute("PRAGMA table_info(workers)")}
        for col, dflt in [("email","''"), ("phone","''"), ("gender","''")]:
            if col not in cols:
                conn.execute(f"ALTER TABLE workers ADD COLUMN {col} TEXT NOT NULL DEFAULT {dflt}")

        if not conn.execute("SELECT 1 FROM workers LIMIT 1").fetchone():
            pw = hashlib.sha256(b"admin").hexdigest()
            conn.execute(
                "INSERT INTO workers (login,password_hash,name,patronymic,surname,worker_code,email,phone,gender,is_admin)"
                " VALUES (?,?,?,?,?,?,?,?,?,?)",
                ("admin", pw, "Михаил", "Сергеевич", "Липухин", "WRK001",
                 "Lipuhin@gmail.com", "+7 982 782-56-41", "мужской", 1)
            )
            for t in [
                ("Junior",  390, 150, 50,  1, 15),
                ("Быстрый", 480,  50, 10,  0, 35),
                ("Базовый", 750, 300, 100, 1, 50),
            ]:
                conn.execute(
                    "INSERT INTO tariffs (name,price,calls_min,sms_count,internet_limit,traffic_gb)"
                    " VALUES (?,?,?,?,?,?)", t)
            conn.execute(
                "INSERT INTO users (surname,name,patronymic,phone,region,tariff_id) VALUES (?,?,?,?,?,?)",
                ("Иванов","Иван","Иванович","+7 800-555-35-35","Ивановская область",3))
            conn.execute(
                "INSERT INTO users (surname,name,patronymic,phone,region,tariff_id) VALUES (?,?,?,?,?,?)",
                ("Петров","Пётр","Петрович","+7 987-654-32-10","Петровская область",2))
            for req in [
                (1,"Смена тарифа","На рассмотрении","Быстрый","Базовый"),
                (1,"Смена отчества","Принято","Иванович","Ивановна"),
                (2,"Смена имени","Отказано","Пётр","Петр"),
                (2,"Смена региона","Принято","Петровская область","Москва"),
            ]:
                conn.execute(
                    "INSERT INTO requests (user_id,purpose,status,new_value,old_value) VALUES (?,?,?,?,?)", req)


# ─── Хелперы ─────────────────────────────────────────────────────────────────
def hash_pw(pw): return hashlib.sha256(pw.encode()).hexdigest()

def render(tmpl, **ctx):
    path = TMPL_DIR / tmpl
    html = path.read_text(encoding="utf-8")
    for k, v in ctx.items():
        html = html.replace("{{"+k+"}}", str(v) if v is not None else "")
    return re.sub(r'\{\{[^}]+\}\}', '', html)

def parse_body(environ):
    try:    length = int(environ.get("CONTENT_LENGTH", 0) or 0)
    except: length = 0
    return dict(urllib.parse.parse_qsl(environ["wsgi.input"].read(length).decode("utf-8")))

def parse_cookies(environ):
    cookies = {}
    for part in environ.get("HTTP_COOKIE","").split(";"):
        if "=" in part:
            k,v = part.strip().split("=",1)
            cookies[k.strip()] = urllib.parse.unquote(v.strip())
    return cookies

def get_worker(environ):
    wid = parse_cookies(environ).get("worker_id")
    if not wid: return None
    with get_db() as conn:
        return conn.execute("SELECT * FROM workers WHERE id=?", (wid,)).fetchone()

def guard(worker):
    if worker is None:
        return ("302 Found",[("Location","/login"),("Content-Type","text/plain")],b"")
    return None

def html_resp(sr, body, status="200 OK", extra=None):
    headers = [("Content-Type","text/html; charset=utf-8")]
    if extra: headers.extend(extra)
    sr(status, headers); return [body.encode("utf-8")]

def redirect(sr, loc, extra=None):
    headers = [("Location",loc),("Content-Type","text/plain")]
    if extra: headers.extend(extra)
    sr("302 Found", headers); return [b""]

def err_block(msg):
    return f'<div class="error-msg">{msg}</div>' if msg else ""

def sel(cur, val): return "selected" if cur==val else ""

def serve_static(path_info, sr):
    rel = path_info[len("/static/"):]
    fp = STAT_DIR / rel
    if not fp.exists():
        sr("404 Not Found",[("Content-Type","text/plain")]); return [b"Not found"]
    mime = {".css":"text/css",".js":"application/javascript",".png":"image/png",
            ".jpg":"image/jpeg",".ttf":"font/ttf"}.get(fp.suffix.lower(),"application/octet-stream")
    sr("200 OK",[("Content-Type",mime)]); return [fp.read_bytes()]

def parse_json_body(environ):
    try:    length = int(environ.get("CONTENT_LENGTH", 0) or 0)
    except: length = 0
    if length == 0: return {}
    return json.loads(environ["wsgi.input"].read(length).decode("utf-8"))

def json_resp(sr, data, status="200 OK"):
    sr(status, [("Content-Type","application/json; charset=utf-8")])
    return [json.dumps(data, ensure_ascii=False).encode("utf-8")]

def row_to_dict(row):
    return dict(row) if row else None


# ─── REST API ─────────────────────────────────────────────────────────────────

def api_tariffs(environ, sr, method):
    if method == "GET":
        with get_db() as conn:
            rows = conn.execute("SELECT * FROM tariffs ORDER BY id").fetchall()
        return json_resp(sr, [row_to_dict(r) for r in rows])
    if method == "POST":
        try:
            d = parse_json_body(environ)
            with get_db() as conn:
                conn.execute(
                    "INSERT INTO tariffs (name,price,calls_min,sms_count,internet_limit,traffic_gb) VALUES (?,?,?,?,?,?)",
                    (d["name"], d["price"], d["calls_min"], d["sms_count"], d["internet_limit"], d["traffic_gb"]))
            return json_resp(sr, {"status": "ok"}, "201 Created")
        except Exception as e:
            return json_resp(sr, {"error": str(e)}, "400 Bad Request")
    return json_resp(sr, {"error": "Method not allowed"}, "405 Method Not Allowed")

def api_tariff(environ, sr, method, tid):
    if method == "GET":
        with get_db() as conn:
            t = conn.execute("SELECT * FROM tariffs WHERE id=?", (tid,)).fetchone()
        return json_resp(sr, row_to_dict(t)) if t else json_resp(sr, {"error": "Not found"}, "404 Not Found")
    if method == "PUT":
        try:
            d = parse_json_body(environ)
            with get_db() as conn:
                conn.execute(
                    "UPDATE tariffs SET name=?,price=?,calls_min=?,sms_count=?,internet_limit=?,traffic_gb=? WHERE id=?",
                    (d["name"], d["price"], d["calls_min"], d["sms_count"], d["internet_limit"], d["traffic_gb"], tid))
            return json_resp(sr, {"status": "ok"})
        except Exception as e:
            return json_resp(sr, {"error": str(e)}, "400 Bad Request")
    if method == "DELETE":
        with get_db() as conn:
            conn.execute("DELETE FROM tariffs WHERE id=?", (tid,))
        return json_resp(sr, {"status": "ok"})
    return json_resp(sr, {"error": "Method not allowed"}, "405 Method Not Allowed")

def api_users(environ, sr, method):
    if method == "GET":
        with get_db() as conn:
            rows = conn.execute("SELECT * FROM users ORDER BY id").fetchall()
        return json_resp(sr, [row_to_dict(r) for r in rows])
    if method == "POST":
        try:
            d = parse_json_body(environ)
            with get_db() as conn:
                conn.execute(
                    "INSERT INTO users (surname,name,patronymic,phone,region,tariff_id) VALUES (?,?,?,?,?,?)",
                    (d["surname"], d["name"], d["patronymic"], d["phone"], d["region"],
                     int(d["tariff_id"]) if d.get("tariff_id") else None))
            return json_resp(sr, {"status": "ok"}, "201 Created")
        except Exception as e:
            return json_resp(sr, {"error": str(e)}, "400 Bad Request")
    return json_resp(sr, {"error": "Method not allowed"}, "405 Method Not Allowed")

def api_user(environ, sr, method, uid):
    if method == "GET":
        with get_db() as conn:
            u = conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        return json_resp(sr, row_to_dict(u)) if u else json_resp(sr, {"error": "Not found"}, "404 Not Found")
    if method == "PUT":
        try:
            d = parse_json_body(environ)
            with get_db() as conn:
                conn.execute(
                    "UPDATE users SET surname=?,name=?,patronymic=?,phone=?,region=?,tariff_id=? WHERE id=?",
                    (d["surname"], d["name"], d["patronymic"], d["phone"], d["region"],
                     int(d["tariff_id"]) if d.get("tariff_id") else None, uid))
            return json_resp(sr, {"status": "ok"})
        except Exception as e:
            return json_resp(sr, {"error": str(e)}, "400 Bad Request")
    if method == "DELETE":
        with get_db() as conn:
            conn.execute("DELETE FROM users WHERE id=?", (uid,))
        return json_resp(sr, {"status": "ok"})
    return json_resp(sr, {"error": "Method not allowed"}, "405 Method Not Allowed")

def api_workers(environ, sr, method):
    if method == "GET":
        with get_db() as conn:
            rows = conn.execute("SELECT id,surname,name,patronymic,worker_code,login FROM workers ORDER BY id").fetchall()
        return json_resp(sr, [row_to_dict(r) for r in rows])
    if method == "POST":
        try:
            d = parse_json_body(environ)
            with get_db() as conn:
                conn.execute(
                    "INSERT INTO workers (surname,name,patronymic,worker_code,login,password_hash,is_admin) VALUES (?,?,?,?,?,?,0)",
                    (d["surname"], d["name"], d["patronymic"], d["worker_code"], d["login"], hash_pw(d["password"])))
            return json_resp(sr, {"status": "ok"}, "201 Created")
        except Exception as e:
            return json_resp(sr, {"error": str(e)}, "400 Bad Request")
    return json_resp(sr, {"error": "Method not allowed"}, "405 Method Not Allowed")

def api_worker(environ, sr, method, wid):
    if method == "GET":
        with get_db() as conn:
            w = conn.execute("SELECT id,surname,name,patronymic,worker_code,login FROM workers WHERE id=?", (wid,)).fetchone()
        return json_resp(sr, row_to_dict(w)) if w else json_resp(sr, {"error": "Not found"}, "404 Not Found")
    if method == "PUT":
        try:
            d = parse_json_body(environ)
            with get_db() as conn:
                conn.execute(
                    "UPDATE workers SET surname=?,name=?,patronymic=?,worker_code=?,login=? WHERE id=?",
                    (d["surname"], d["name"], d["patronymic"], d["worker_code"], d["login"], wid))
            return json_resp(sr, {"status": "ok"})
        except Exception as e:
            return json_resp(sr, {"error": str(e)}, "400 Bad Request")
    if method == "DELETE":
        with get_db() as conn:
            conn.execute("DELETE FROM workers WHERE id=?", (wid,))
        return json_resp(sr, {"status": "ok"})
    return json_resp(sr, {"error": "Method not allowed"}, "405 Method Not Allowed")

def api_requests(environ, sr, method):
    if method == "GET":
        with get_db() as conn:
            rows = conn.execute("SELECT * FROM requests ORDER BY id").fetchall()
        return json_resp(sr, [row_to_dict(r) for r in rows])
    return json_resp(sr, {"error": "Method not allowed"}, "405 Method Not Allowed")

def api_request(environ, sr, method, rid):
    if method == "GET":
        with get_db() as conn:
            r = conn.execute("SELECT * FROM requests WHERE id=?", (rid,)).fetchone()
        return json_resp(sr, row_to_dict(r)) if r else json_resp(sr, {"error": "Not found"}, "404 Not Found")
    if method == "PUT":
        try:
            d = parse_json_body(environ)
            with get_db() as conn:
                conn.execute("UPDATE requests SET status=? WHERE id=?", (d["status"], rid))
            return json_resp(sr, {"status": "ok"})
        except Exception as e:
            return json_resp(sr, {"error": str(e)}, "400 Bad Request")
    return json_resp(sr, {"error": "Method not allowed"}, "405 Method Not Allowed")


# ─── WSGI ─────────────────────────────────────────────────────────────────────
def application(environ, start_response):
    sr       = start_response
    method   = environ["REQUEST_METHOD"]
    path     = (environ.get("PATH_INFO","/").rstrip("/") or "/")
    qs       = urllib.parse.parse_qs(environ.get("QUERY_STRING",""))
    worker   = get_worker(environ)

    if path.startswith("/static/"): return serve_static(path, sr)

    # ── REST API ──────────────────────────────────────────────────────────────
    if path == "/api/tariffs":
        return api_tariffs(environ, sr, method)
    m = re.match(r'^/api/tariffs/(\d+)$', path)
    if m: return api_tariff(environ, sr, method, m.group(1))

    if path == "/api/users":
        return api_users(environ, sr, method)
    m = re.match(r'^/api/users/(\d+)$', path)
    if m: return api_user(environ, sr, method, m.group(1))

    if path == "/api/workers":
        return api_workers(environ, sr, method)
    m = re.match(r'^/api/workers/(\d+)$', path)
    if m: return api_worker(environ, sr, method, m.group(1))

    if path == "/api/requests":
        return api_requests(environ, sr, method)
    m = re.match(r'^/api/requests/(\d+)$', path)
    if m: return api_request(environ, sr, method, m.group(1))

    # ── / ────────────────────────────────────────────────────────────────────
    if path == "/":
        body = render("landing.html") if worker is None else render("home.html")
        return html_resp(sr, body)

    # ── /login ───────────────────────────────────────────────────────────────
    if path == "/login":
        if method == "POST":
            d = parse_body(environ)
            with get_db() as conn:
                w = conn.execute(
                    "SELECT * FROM workers WHERE login=? AND password_hash=?",
                    (d.get("login","").strip(), hash_pw(d.get("password","")))
                ).fetchone()
            if w:
                cookie = f"worker_id={w['id']}; Path=/; HttpOnly"
                return redirect(sr, "/", [("Set-Cookie", cookie)])
            return html_resp(sr, render("login.html", error_block=err_block("Неверный логин или пароль")))
        return html_resp(sr, render("login.html", error_block=""))

    # ── /register ────────────────────────────────────────────────────────────
    if path == "/register":
        if method == "POST":
            d = parse_body(environ)
            if d.get("password") != d.get("password2"):
                return html_resp(sr, render("register.html", error_block=err_block("Пароли не совпадают")))
            try:
                with get_db() as conn:
                    conn.execute(
                        "INSERT INTO workers (login,password_hash,name,patronymic,surname,worker_code)"
                        " VALUES (?,?,?,?,?,?)",
                        (d.get("login","").strip(), hash_pw(d.get("password","")),
                         d.get("name","").strip(), d.get("patronymic","").strip(),
                         d.get("surname","").strip(), d.get("worker_code","").strip())
                    )
            except sqlite3.IntegrityError:
                return html_resp(sr, render("register.html", error_block=err_block("Логин или код работника уже занят")))
            return redirect(sr, "/login")
        return html_resp(sr, render("register.html", error_block=""))

    # ── /logout ──────────────────────────────────────────────────────────────
    if path == "/logout":
        return redirect(sr, "/", [("Set-Cookie","worker_id=; Path=/; Max-Age=0")])

    # ── /profile ─────────────────────────────────────────────────────────────
    if path == "/profile":
        g = guard(worker); 
        if g: s,h,b=g; sr(s,h); return [b]
        if method == "POST":
            d = parse_body(environ)
            with get_db() as conn:
                conn.execute(
                    "UPDATE workers SET name=?,patronymic=?,surname=?,email=?,phone=?,gender=? WHERE id=?",
                    (d.get("name",worker["name"]).strip(),
                     d.get("patronymic",worker["patronymic"]).strip(),
                     d.get("surname",worker["surname"]).strip(),
                     d.get("email", worker["email"]).strip(),
                     d.get("phone", worker["phone"]).strip(),
                     (d.get("gender") or d.get("_gender_hidden") or worker["gender"]).strip(),
                     worker["id"])
                )
            return redirect(sr, "/profile")
        gender = worker["gender"] or ""
        return html_resp(sr, render("profile.html",
            w_name=worker["name"], patronymic=worker["patronymic"], surname=worker["surname"],
            email=worker["email"] or "–", email_raw=worker["email"] or "",
            phone=worker["phone"] or "–",  phone_raw=worker["phone"] or "",
            gender=worker["gender"] or "–",
            sel_none="selected" if not gender else "",
            sel_m="selected" if gender=="мужской" else "",
            sel_f="selected" if gender=="женский" else ""))

    # ── /menu ────────────────────────────────────────────────────────────────
    if path == "/menu":
        g = guard(worker);
        if g: s,h,b=g; sr(s,h); return [b]
        # SVG иконки для меню
        users_icon = """<svg viewBox="0 0 80 60" xmlns="http://www.w3.org/2000/svg" fill="none" stroke="#000" stroke-width="4">
          <circle cx="28" cy="20" r="14"/><path d="M2 58 Q2 40 28 40 Q54 40 54 58Z"/>
          <circle cx="58" cy="18" r="11"/><path d="M44 56 Q46 42 58 42 Q78 42 78 56Z"/>
        </svg>"""
        requests_icon = """<svg viewBox="0 0 70 80" xmlns="http://www.w3.org/2000/svg" fill="none" stroke="#000" stroke-width="4">
          <rect x="8" y="4" width="46" height="58" rx="4"/><rect x="52" y="28" width="16" height="48" rx="3" fill="white" stroke="#000"/>
          <line x1="16" y1="20" x2="46" y2="20"/><line x1="16" y1="32" x2="46" y2="32"/>
          <line x1="16" y1="44" x2="36" y2="44"/>
          <circle cx="60" cy="66" r="10" fill="#3FD55C" stroke="#000"/>
          <path d="M55 66 L59 70 L66 62" stroke="#000" stroke-width="3"/>
        </svg>"""

        user_col = ""
        requests_col = ""
        if worker["is_admin"]:
            user_col = f"""
            <div class="menu-col">
              <div class="col-icon">{users_icon}</div>
              <a href="/users/add" class="menu-tile">Добавить<br>пользователя</a>
              <a href="/users"     class="menu-tile">Список<br>пользователей</a>
            </div>"""
            requests_col = f"""
            <div class="menu-col">
              <div class="col-icon">{requests_icon}</div>
              <a href="/requests" class="menu-tile">Заявки на<br>смену данных</a>
            </div>"""
        return html_resp(sr, render("menu.html", user_col=user_col, requests_col=requests_col))

    # ── /tariffs ─────────────────────────────────────────────────────────────
    if path == "/tariffs":
        g = guard(worker);
        if g: s,h,b=g; sr(s,h); return [b]
        search = qs.get("search",[""])[0]
        sort   = qs.get("sort",["price"])[0]
        order  = qs.get("order",["asc"])[0]
        if sort not in {"price","name","calls_min","traffic_gb"}: sort = "price"
        direction = "DESC" if order=="desc" else "ASC"
        with get_db() as conn:
            rows = conn.execute(
                f"SELECT * FROM tariffs {'WHERE name LIKE ?' if search else ''} ORDER BY {sort} {direction}",
                (f"%{search}%",) if search else ()
            ).fetchall()
        cards = ""
        for t in rows:
            # speed_limit только если нет ограничения, иначе пустая строка
            speed_text = "без ограничения скорости" if not t["internet_limit"] else ""
            if worker["is_admin"]:
                edit_href = f"/tariffs/edit/{t['id']}"
            else:
                edit_href = "#"
            price_fmt = int(t["price"]) if t["price"] == int(t["price"]) else t["price"]
            cards += render("_tariff_card.html",
                edit_href=edit_href,
                name=t["name"],
                price=price_fmt,
                calls=t["calls_min"], sms=t["sms_count"],
                traffic_gb=t["traffic_gb"], speed_text=speed_text)
        next_ord_t = "desc" if order == "asc" else "asc"
        return html_resp(sr, render("tariffs.html",
            cards=cards, search=search, sort=sort, order=order,
            next_order=next_ord_t,
            sel_price=sel(sort,"price"), sel_name=sel(sort,"name"),
            sel_traffic=sel(sort,"traffic_gb"), sel_calls=sel(sort,"calls_min"),
            sel_asc=sel(order,"asc"), sel_desc=sel(order,"desc")))

    if path == "/tariffs/create":
        g = guard(worker);
        if g: s,h,b=g; sr(s,h); return [b]
        if not worker["is_admin"]: return redirect(sr, "/tariffs")
        if method == "POST":
            d = parse_body(environ)
            try:
                with get_db() as conn:
                    conn.execute(
                        "INSERT INTO tariffs (name,price,calls_min,sms_count,internet_limit,traffic_gb)"
                        " VALUES (?,?,?,?,?,?)",
                        (d["name"], float(d["price"]), int(d["calls"]),
                         int(d["sms"]), int(d.get("internet_limit","1")), float(d["traffic"]))
                    )
            except Exception as e:
                il = d.get("internet_limit","1")
                return html_resp(sr, render("tariff_form.html",
                    form_title="Создание тарифа", form_action="/tariffs/create",
                    name=d.get("name",""), price=d.get("price",""), calls=d.get("calls",""),
                    sms=d.get("sms",""), internet_limit=il,
                    cls_yes="active" if il=="1" else "", cls_no="active" if il=="0" else "",
                    traffic=d.get("traffic",""), delete_btn="", cancel_url="/menu", error_block=err_block(str(e))))
            return redirect(sr, "/tariffs")
        return html_resp(sr, render("tariff_form.html",
            form_title="Создание тарифа", form_action="/tariffs/create",
            name="", price="", calls="", sms="",
            cls_yes="active", cls_no="", internet_limit=1,
            traffic="", delete_btn="", cancel_url="/menu", error_block=""))

    if path.startswith("/tariffs/edit/"):
        g = guard(worker);
        if g: s,h,b=g; sr(s,h); return [b]
        if not worker["is_admin"]: return redirect(sr, "/tariffs")
        tid = path.split("/")[-1]
        with get_db() as conn:
            t = conn.execute("SELECT * FROM tariffs WHERE id=?", (tid,)).fetchone()
        if not t: return redirect(sr, "/tariffs")
        if method == "POST":
            d = parse_body(environ)
            if "delete" in d:
                with get_db() as conn:
                    conn.execute("DELETE FROM tariffs WHERE id=?", (tid,))
                return redirect(sr, "/tariffs")
            with get_db() as conn:
                conn.execute(
                    "UPDATE tariffs SET name=?,price=?,calls_min=?,sms_count=?,internet_limit=?,traffic_gb=? WHERE id=?",
                    (d["name"], float(d["price"]), int(d["calls"]),
                     int(d["sms"]), int(d.get("internet_limit","1")), float(d["traffic"]), tid)
                )
            return redirect(sr, "/tariffs")
        del_btn = '<button type="submit" name="delete" value="1" form="tf" class="btn btn-red">Удалить</button>'
        return html_resp(sr, render("tariff_form.html",
            form_title="Редактирование тарифа", form_action=f"/tariffs/edit/{tid}",
            name=t["name"], price=t["price"], calls=t["calls_min"], sms=t["sms_count"],
            sel_yes="selected" if t["internet_limit"] else "",
            sel_no="selected"  if not t["internet_limit"] else "",
            traffic=t["traffic_gb"],
            delete_btn=del_btn, cancel_url="/tariffs", error_block=""))

    # ── /users ───────────────────────────────────────────────────────────────
    if path == "/users":
        g = guard(worker);
        if g: s,h,b=g; sr(s,h); return [b]
        if not worker["is_admin"]: return redirect(sr, "/menu")
        search = qs.get("search",[""])[0]
        sort   = qs.get("sort",["surname"])[0]
        order  = qs.get("order",["asc"])[0]
        if sort not in {"surname","phone","region"}: sort = "surname"
        direction = "DESC" if order=="desc" else "ASC"
        with get_db() as conn:
            rows = conn.execute(
                f"SELECT u.*,t.name as tariff_name FROM users u "
                f"LEFT JOIN tariffs t ON u.tariff_id=t.id "
                f"{'WHERE u.surname LIKE ? OR u.name LIKE ? OR u.phone LIKE ?' if search else ''}"
                f" ORDER BY u.{sort} {direction}",
                (f"%{search}%",f"%{search}%",f"%{search}%") if search else ()
            ).fetchall()
        cards = "".join(render("_user_card.html",
            uid=u["id"],
            fio=f"{u['surname']} {u['name']} {u['patronymic']}",
            phone=u["phone"], tariff=u["tariff_name"] or "–", region=u["region"]
        ) for u in rows)
        next_ord = "desc" if order=="asc" else "asc"
        return html_resp(sr, render("users.html",
            cards=cards, search=search, sort=sort, order=order,
            sel_surname=sel(sort,"surname"), sel_phone=sel(sort,"phone"), sel_region=sel(sort,"region"),
            sel_asc=sel(order,"asc"), sel_desc=sel(order,"desc"),
            next_order=next_ord))

    if path == "/users/add":
        g = guard(worker);
        if g: s,h,b=g; sr(s,h); return [b]
        if not worker["is_admin"]: return redirect(sr, "/users")
        with get_db() as conn:
            tariffs = conn.execute("SELECT id,name FROM tariffs ORDER BY name").fetchall()
        def t_opts(sel_id=None):
            return "".join(
                f'<option value="{t["id"]}"{"selected" if sel_id and str(t["id"])==str(sel_id) else ""}>{t["name"]}</option>'
                for t in tariffs)
        if method == "POST":
            d = parse_body(environ)
            try:
                with get_db() as conn:
                    conn.execute(
                        "INSERT INTO users (surname,name,patronymic,phone,region,tariff_id) VALUES (?,?,?,?,?,?)",
                        (d["surname"],d["name"],d["patronymic"],d["phone"],d["region"],
                         int(d["tariff_id"]) if d.get("tariff_id") else None)
                    )
            except sqlite3.IntegrityError:
                return html_resp(sr, render("user_form.html",
                    form_title="Добавление пользователя", form_action="/users/add",
                    surname=d.get("surname",""), name=d.get("name",""),
                    patronymic=d.get("patronymic",""), phone=d.get("phone",""),
                    region=d.get("region",""), tariff_opts=t_opts(d.get("tariff_id")),
                    delete_btn="", cancel_url="/menu", error_block=err_block("Телефон уже занят")))
            return redirect(sr, "/users")
        return html_resp(sr, render("user_form.html",
            form_title="Добавление пользователя", form_action="/users/add",
            surname="", name="", patronymic="", phone="", region="",
            tariff_opts=t_opts(), delete_btn="", cancel_url="/menu", error_block=""))

    if path.startswith("/users/edit/"):
        g = guard(worker);
        if g: s,h,b=g; sr(s,h); return [b]
        if not worker["is_admin"]: return redirect(sr, "/users")
        uid = path.split("/")[-1]
        with get_db() as conn:
            u = conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
            tariffs = conn.execute("SELECT id,name FROM tariffs ORDER BY name").fetchall()
        if not u: return redirect(sr, "/users")
        if method == "POST":
            d = parse_body(environ)
            if "delete" in d:
                with get_db() as conn:
                    conn.execute("DELETE FROM users WHERE id=?", (uid,))
                return redirect(sr, "/users")
            with get_db() as conn:
                conn.execute(
                    "UPDATE users SET surname=?,name=?,patronymic=?,phone=?,region=?,tariff_id=? WHERE id=?",
                    (d["surname"],d["name"],d["patronymic"],d["phone"],d["region"],
                     int(d["tariff_id"]) if d.get("tariff_id") else None, uid)
                )
            return redirect(sr, "/users")
        t_opts = "".join(
            f'<option value="{t["id"]}"{"selected" if u["tariff_id"]==t["id"] else ""}>{t["name"]}</option>'
            for t in tariffs)
        del_btn = '<button type="submit" name="delete" value="1" form="uf" class="btn btn-red">Удалить</button>'
        return html_resp(sr, render("user_form.html",
            form_title="Редактирование пользователя", form_action=f"/users/edit/{uid}",
            surname=u["surname"], name=u["name"], patronymic=u["patronymic"],
            phone=u["phone"], region=u["region"], tariff_opts=t_opts,
            delete_btn=del_btn, cancel_url="/users", error_block=""))

    # ── /requests ────────────────────────────────────────────────────────────
    if path == "/requests":
        g = guard(worker);
        if g: s,h,b=g; sr(s,h); return [b]
        if not worker["is_admin"]: return redirect(sr, "/menu")
        search = qs.get("search",[""])[0]
        sort   = qs.get("sort",["id"])[0]
        order  = qs.get("order",["asc"])[0]
        if sort not in {"id","purpose","status"}: sort = "id"
        direction = "DESC" if order=="desc" else "ASC"
        with get_db() as conn:
            rows = conn.execute(
                f"SELECT r.* FROM requests r "
                f"{'WHERE r.purpose LIKE ? OR r.status LIKE ?' if search else ''}"
                f" ORDER BY r.{sort} {direction}",
                (f"%{search}%",f"%{search}%") if search else ()
            ).fetchall()
        sc = {"На рассмотрении":"pending","Принято":"accepted","Отказано":"rejected"}
        req_rows = ""
        for r in rows:
            cls = sc.get(r["status"], "")
            rid = r["id"]
            can_delete = r["status"] in ("Принято", "Отказано")
            # Корзина: красная и активная для рассмотренных, серая и задизейблена для остальных
            if can_delete:
                basket = (
                    f'<form method="post" action="/requests/{rid}/delete" style="margin:0">'
                    f'<button type="submit" class="del-btn can-delete"'
                    f' onclick="">'
                    f'<img src="/static/img/shoppingbasket2line.png" alt="del" style="width:24px;height:24px;object-fit:contain;filter:invert(1);">'
                    f'</button></form>'
                )
            else:
                basket = (
                    f'<button type="button" class="del-btn" disabled>'
                    f'<img src="/static/img/shoppingbasket2line.png" alt="del" style="width:24px;height:24px;object-fit:contain;opacity:.45;">'
                    f'</button>'
                )
            nav = f"location.href='/requests/{rid}'"
            req_rows += (
                f'<div class="req-row {cls}">'
                f'  <div class="req-cell" onclick="{nav}" style="cursor:pointer">{rid}</div>'
                f'  <div class="req-cell left" onclick="{nav}" style="cursor:pointer">{r["purpose"]}</div>'
                f'  <div class="req-cell left" onclick="{nav}" style="cursor:pointer">{r["status"]}</div>'
                f'  <div class="req-basket">{basket}</div>'
                f'</div>'
            )
        next_ord2 = "desc" if order=="asc" else "asc"
        return html_resp(sr, render("requests.html",
            req_rows=req_rows, search=search, sort=sort, order=order,
            sel_id=sel(sort,"id"), sel_purpose=sel(sort,"purpose"), sel_status=sel(sort,"status"),
            sel_asc=sel(order,"asc"), sel_desc=sel(order,"desc"),
            next_order=next_ord2))

    # Удаление заявки
    if path.endswith("/delete") and "/requests/" in path and method == "POST":
        g = guard(worker);
        if g: s,h,b=g; sr(s,h); return [b]
        if not worker["is_admin"]: return redirect(sr, "/menu")
        rid = path.split("/")[-2]
        with get_db() as conn:
            conn.execute("DELETE FROM requests WHERE id=? AND status IN ('Принято','Отказано')", (rid,))
        return redirect(sr, "/requests")

    if re.match(r'^/requests/\d+$', path):
        g = guard(worker);
        if g: s,h,b=g; sr(s,h); return [b]
        if not worker["is_admin"]: return redirect(sr, "/menu")
        rid = path.split("/")[-1]
        with get_db() as conn:
            r = conn.execute(
                "SELECT r.*,u.surname,u.name,u.patronymic,u.phone,u.region,"
                "t.name as tariff_name FROM requests r "
                "JOIN users u ON r.user_id=u.id "
                "LEFT JOIN tariffs t ON u.tariff_id=t.id WHERE r.id=?", (rid,)
            ).fetchone()
        if not r: return redirect(sr, "/requests")
        if method == "POST":
            d = parse_body(environ)
            decision = d.get("decision","")
            if decision in ("Принято","Отказано"):
                with get_db() as conn:
                    conn.execute("UPDATE requests SET status=? WHERE id=?", (decision, rid))
            return redirect(sr, "/requests")

        sc = {"На рассмотрении":"pending","Принято":"accepted","Отказано":"rejected"}

        purpose = r["purpose"]
        # Какое поле меняется
        change_field_map = {
            "Смена тарифа":   "Тариф",
            "Смена имени":    "Имя",
            "Смена отчества": "Отчество",
            "Смена фамилии":  "Фамилия",
            "Смена региона":  "Регион",
        }
        changing_field = change_field_map.get(purpose, purpose)

        def cmp_row(label, left_val, right_val=""):
            return (
                f'<div class="cmp-row">'
                f'<div class="cmp-label">{label}</div>'
                f'<div class="cmp-box">{left_val}</div>'
                f'<div class="cmp-box">{right_val}</div>'
                f'</div>'
            )

        # Все поля: слева установленное, справа – ТОЛЬКО изменяемое поле
        all_fields = [
            ("Тариф",    r["tariff_name"] or "–"),
            ("Фамилия",  r["surname"]),
            ("Имя",      r["name"]),
            ("Отчество", r["patronymic"]),
            ("Регион",   r["region"]),
        ]
        rows_html = ""
        for field_label, field_val in all_fields:
            right = r["new_value"] or "–" if field_label == changing_field else ""
            rows_html += cmp_row(field_label, field_val, right)
        compare_rows = rows_html

        if r["status"] == "На рассмотрении":
            decision_form = (
                f'<form method="post" action="/requests/{rid}">'
                f'<div class="form-actions">'
                f'<button name="decision" value="Отказано" class="btn btn-red">Отказать</button>'
                f'<button type="button" class="btn btn-gray" onclick="location.href=\'/requests\'">Выйти</button>'
                f'<button name="decision" value="Принято"  class="btn btn-green">Принять</button>'
                f'</div></form>'
            )
        else:
            decision_form = (
                f'<div class="form-actions">'
                f'<button type="button" class="btn btn-gray" onclick="location.href=\'/requests\'">Выйти</button>'
                f'</div>'
            )

        return html_resp(sr, render("request_detail.html",
            rid=r["id"],
            fio=f"{r['surname']} {r['name']} {r['patronymic']}",
            phone=r["phone"], purpose=purpose, status=r["status"],
            status_class=sc.get(r["status"],""),
            old_value=r["old_value"] or "–", new_value=r["new_value"] or "–",
            compare_rows=compare_rows, decision_form=decision_form,
            tariff=r["tariff_name"] or "–", region=r["region"],
            surname=r["surname"], name=r["name"], patronymic=r["patronymic"]))

    sr("404 Not Found",[("Content-Type","text/plain; charset=utf-8")])
    return ["Страница не найдена".encode()]


init_db()

if __name__ == "__main__":
    from wsgiref.simple_server import make_server
    port = int(os.environ.get("PORT", 8080))
    print(f"Сервер запущен: http://localhost:{port}")
    print("Логин: admin  |  Пароль: admin")
    with make_server("", port, application) as httpd:
        httpd.serve_forever()
