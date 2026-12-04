import os
import sqlite3
from functools import wraps
from flask import Flask, g, redirect, render_template, session, url_for
from werkzeug.security import generate_password_hash

app = Flask(__name__)
app.secret_key = "chave-secreta"

DATABASE = "cardapio.db"

@app.template_filter("brl")
def formatar_brl(valor):
    """Formata valores numéricos no padrão brasileiro (R$0,00)"""
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

def get_db():
    """Abre uma conexão SQLite reutilizada durante a requisição atual"""
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(exception):
    """Encerra a conexão com o banco ao fim de cada requisiçao"""
    db = g.pop("db", None)
    if db is not None:
        db.close()

def init_db():
    """Inicializa o banco a partir do schema.sql e cria o usuário admin padrão"""
    conn = sqlite3.connect(DATABASE)
    with open("schema.sql", "r", encoding="utf-8") as f:
        conn.executescript(f.read())

    senha_hash = generate_password_hash("admin123")
    conn.execute(
        "INSERT INTO usuarios (username, hash) VALUES (?, ?)",
        ("admin", senha_hash),
    )
    conn.commit()
    conn.close()
    print("Banco cardapio.db criado com sucesso. Usuário padrão: admin / admin123")

def login_required(f):
    """Restringe acesso às rotas internas da equipe"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if session.get("user_id") is None:
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated_function

@app.route("/")
def cardapio():
    db = get_db()
    produtos = db.execute(
        "SELECT * FROM produtos WHERE disponivel = 1 ORDER BY categoria, nome"
    ).fetchall()

    #Agrupa os produtos por categoria: {"Lanche": [], "Bebidas": []}
    categorias = {}
    for produto in produtos:
        cat = produto["categoria"]
        categorias.setdefault(cat, []).append(produto)

    return render_template("cardapio.html", categorias=categorias)

@app.route("/login")
def login():
    return "Página de login em construção"

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("cardapio"))

@app.route("/cozinha")
@login_required
def cozinha():
    return "Painel da cozinha em construção"

@app.route("/admin/produtos")
@login_required
def admin_produtos():
    return "Painel administrativo em construção"

if __name__ == "__main__":
    if not os.path.exists(DATABASE):
        init_db()
    app.run(debug=True)

