import os
import sqlite3
from datetime import timedelta
from functools import wraps
from flask import Flask, abort, flash, g, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash
from datetime import datetime, timedelta, timezone

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "chave-secreta-local-alterar-em-producao")
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=8)

DATABASE = "cardapio.db"

STATUS_VALIDOS = ("Pendente", "Em preparo", "Pronto", "Entregue", "Cancelado")

FUSO_BR = timezone(timedelta(hours=-3))

@app.template_filter("brl")
def formatar_brl(valor):
    """Formata valores numéricos no padrão brasileiro (R$0,00)"""
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


@app.template_filter("data_br")
def formatar_data_br(valor):
    """Converte timestamp UTC do SQLite para data/hora no padrão brasileiro."""
    if not valor:
        return ""
    try:
        dt_utc = datetime.strptime(str(valor), "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        dt_local = dt_utc.astimezone(FUSO_BR)
        return dt_local.strftime("%d/%m/%Y às %H:%M")
    except ValueError:
        return str(valor)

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
        user_id = session.get("user_id")
        if user_id is None:
            if request.path.startswith("/api/"):
                return jsonify({"erro": "Autenticação necessária."}), 401
            return redirect(url_for("login"))

        db = get_db()
        usuario = db.execute(
            "SELECT id FROM usuarios WHERE id = ?", (user_id,)
        ).fetchone()

        if usuario is None:
            session.clear()
            if request.path.startswith("/api/"):
                return jsonify({"erro": "Sessão inválida."}), 401
            return redirect(url_for("login"))

        return f(*args, **kwargs)
    return decorated_function


@app.after_request
def configurar_headers_seguranca(response):
    """Evita que o navegador guarde em cache páginas restritas da equipe."""
    if request.path.startswith(("/cozinha", "/admin", "/api/")):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
    return response


def buscar_pedidos_ativos(db):
    """Retorna os pedidos ainda não entregues junto com seus itens"""
    pedidos_rows = db.execute(
        """
        SELECT id, mesa, observacao, status, total, criado_em
        FROM pedidos
        WHERE status NOT IN ('Entregue', 'Cancelado')
        ORDER BY id ASC
        """
    ).fetchall()

    pedidos = []
    for p in pedidos_rows:
        itens_rows = db.execute(
            """
            SELECT p.nome, ip.quantidade
            FROM itens_pedido ip
            JOIN produtos p ON p.id = ip.produto_id
            WHERE ip.pedido_id = ?
            """,
            (p["id"],),
        ).fetchall()

        pedidos.append({
            "id": p["id"],
            "mesa": p["mesa"],
            "observacao": p["observacao"] or "",
            "status": p["status"],
            "total": p["total"],
            "criado_em": formatar_data_br(p["criado_em"]),
            "itens": [
                {"nome": item["nome"], "quantidade": item["quantidade"]}
                for item in itens_rows
            ],
        })

    return pedidos


def validar_dados_produto(form):
    """Valida e normaliza os campos do formulário de produto."""
    nome = form.get("nome", "").strip()
    descricao = form.get("descricao", "").strip()
    categoria = form.get("categoria", "").strip()
    preco_texto = form.get("preco", "").strip().replace(",", ".")

    if not nome or not descricao or not categoria or not preco_texto:
        return None, "Preencha nome, categoria, preço e descrição."

    try:
        preco = round(float(preco_texto), 2)
    except ValueError:
        return None, "Informe um preço válido (ex: 24,90)."

    if preco <= 0:
        return None, "O preço deve ser maior que zero."

    return {
        "nome": nome,
        "descricao": descricao,
        "categoria": categoria,
        "preco": preco,
    }, None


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


@app.route("/fazer-pedido", methods=["POST"])
def fazer_pedido():
    dados = request.get_json(silent=True) or {}

    try:
        mesa = int(dados.get("mesa", 0))
    except (TypeError, ValueError):
        return jsonify({"erro": "Número da mesa inválido."}), 400

    itens = dados.get("itens", [])
    observacao = str(dados.get("observacao", "")).strip()

    if mesa < 1 or not isinstance(itens, list) or len(itens) == 0:
        return jsonify({"erro": "Informe a mesa e ao menos um item."}), 400

    db = get_db()
    itens_validados = []
    produtos_indisponiveis = []
    ids_indisponiveis = []
    produtos_atualizados = []
    total = 0.0

    for item in itens:
        if not isinstance(item, dict):
            return jsonify({"erro": "Formato de item inválido."}), 400

        try:
            produto_id = int(item.get("produto_id"))
            quantidade = int(item.get("quantidade"))
        except (TypeError, ValueError):
            return jsonify({"erro": "Dados de produto ou quantidade inválidos."}), 400

        if quantidade <= 0:
            continue

        produto = db.execute(
            "SELECT id, nome, descricao, preco, disponivel FROM produtos WHERE id = ?",
            (produto_id,),
        ).fetchone()

        if not produto:
            produtos_indisponiveis.append(f"Produto #{produto_id}")
            ids_indisponiveis.append(produto_id)
            continue

        if not produto["disponivel"]:
            produtos_indisponiveis.append(produto["nome"])
            ids_indisponiveis.append(produto["id"])
            continue

        # Compara os dados atuais do banco com o que o cliente viu na tela
        alteracoes = []

        nome_esperado = item.get("nome_esperado")
        if nome_esperado is not None:
            if str(nome_esperado).strip() != (produto["nome"] or "").strip():
                alteracoes.append("nome")

        descricao_esperada = item.get("descricao_esperada")
        if descricao_esperada is not None:
            desc_cliente = str(descricao_esperada).replace("\r\n", "\n").strip()
            desc_banco = (produto["descricao"] or "").replace("\r\n", "\n").strip()
            if desc_cliente != desc_banco:
                alteracoes.append("descrição")

        preco_esperado = item.get("preco_esperado")
        if preco_esperado is not None:
            try:
                if round(float(preco_esperado), 2) != round(float(produto["preco"]), 2):
                    alteracoes.append("preço")
            except (TypeError, ValueError):
                return jsonify({"erro": "Preço de referência inválido."}), 400

        if alteracoes:
            produtos_atualizados.append({
                "produto_id": produto["id"],
                "nome": produto["nome"],
                "descricao": produto["descricao"] or "",
                "preco": produto["preco"],
                "alteracoes": alteracoes,
            })
            continue

        total += produto["preco"] * quantidade
        itens_validados.append((produto["id"], quantidade, produto["preco"]))

    # Bloqueia se houver itens indisponíveis ou com informações alteradas
    if produtos_indisponiveis or produtos_atualizados:
        mensagens = []

        if produtos_indisponiveis:
            if len(produtos_indisponiveis) == 1:
                mensagens.append(
                    f'O produto "{produtos_indisponiveis[0]}" não está mais disponível no estoque.'
                )
            else:
                lista = ", ".join(produtos_indisponiveis)
                mensagens.append(
                    f"Os seguintes produtos não estão mais disponíveis no estoque: {lista}."
                )

        if produtos_atualizados:
            detalhes = [f'"{p["nome"]}"' for p in produtos_atualizados]
            if len(detalhes) == 1:
                mensagens.append(
                    f"O produto {detalhes[0]} teve suas informações atualizadas."
                )
            else:
                mensagens.append(
                    f"Os seguintes produtos tiveram informações atualizadas: {', '.join(detalhes)}."
                )

        return jsonify({
            "erro": " ".join(mensagens),
            "ids_indisponiveis": ids_indisponiveis,
            "produtos_atualizados": produtos_atualizados,
        }), 409

    if not itens_validados:
        return jsonify({"erro": "Adicione pelo menos um produto válido ao carrinho."}), 400

    total = round(total, 2)

    cursor = db.execute(
        "INSERT INTO pedidos (mesa, observacao, total) VALUES (?, ?, ?)",
        (mesa, observacao, total),
    )
    pedido_id = cursor.lastrowid

    for produto_id, quantidade, preco_unitario in itens_validados:
        db.execute(
            """
            INSERT INTO itens_pedido (pedido_id, produto_id, quantidade, preco_unitario)
            VALUES (?, ?, ?, ?)
            """,
            (pedido_id, produto_id, quantidade, preco_unitario),
        )

    db.commit()

    meus_pedidos = session.get("meus_pedidos", [])
    if pedido_id not in meus_pedidos:
        meus_pedidos.append(pedido_id)
    session["meus_pedidos"] = meus_pedidos

    return jsonify({"pedido_id": pedido_id, "total": total}), 201


@app.route("/pedido/<int:pedido_id>")
def pedido_status(pedido_id):
    meus_pedidos = session.get("meus_pedidos", [])
    eh_equipe = session.get("user_id") is not None

    if not eh_equipe and pedido_id not in meus_pedidos:
        flash("Você não tem permissão para visualizar este pedido.", "warning")
        return redirect(url_for("cardapio"))
    
    db = get_db()
    pedido = db.execute(
        "SELECT * FROM pedidos WHERE id = ?", (pedido_id,)
    ).fetchone()

    if pedido is None:
        abort(404)

    itens = db.execute(
        """
        SELECT p.nome, ip.quantidade, ip.preco_unitario
        FROM itens_pedido ip
        JOIN produtos p ON p.id = ip.produto_id
        WHERE ip.pedido_id = ?
        """,
        (pedido_id,),
    ).fetchall()

    return render_template("pedido_status.html", pedido=pedido, itens=itens)


@app.route("/api/pedido/<int:pedido_id>/status")
def api_status_pedido_cliente(pedido_id):
    meus_pedidos = session.get("meus_pedidos", [])
    eh_equipe = session.get("user_id") is not None

    if not eh_equipe and pedido_id not in meus_pedidos:
        return jsonify({"erro": "Acesso não autorizado."}), 403

    db = get_db()
    pedido = db.execute(
        "SELECT id, status FROM pedidos WHERE id = ?",
        (pedido_id,),
    ).fetchone()

    if pedido is None:
        return jsonify({"erro": "Pedido não encontrado."}), 404

    return jsonify({
        "id": pedido["id"],
        "status": pedido["status"],
    })


@app.route("/meus-pedidos")
def meus_pedidos():
    ids = [int(i) for i in session.get("meus_pedidos", []) if str(i).isdigit()]
    pedidos = []

    if ids:
        db = get_db()
        placeholders = ",".join("?" for _ in ids)
        pedidos_rows = db.execute(
            f"""
            SELECT id, mesa, observacao, status, total, criado_em
            FROM pedidos
            WHERE id IN ({placeholders})
            ORDER BY id DESC
            """,
            ids,
        ).fetchall()

        for p in pedidos_rows:
            itens_rows = db.execute(
                """
                SELECT p.nome, ip.quantidade
                FROM itens_pedido ip
                JOIN produtos p ON p.id = ip.produto_id
                WHERE ip.pedido_id = ?
                """,
                (p["id"],),
            ).fetchall()

            pedidos.append({
                "id": p["id"],
                "mesa": p["mesa"],
                "observacao": p["observacao"] or "",
                "status": p["status"],
                "total": p["total"],
                "criado_em": p["criado_em"],
                "itens": itens_rows,
            })

    return render_template("meus_pedidos.html", pedidos=pedidos)


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id") is not None:
        return redirect(url_for("cozinha"))

    erro = None

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if not username or not password:
            erro = "Preencha usuário e senha."
        else:
            db = get_db()
            usuario = db.execute(
                "SELECT * FROM usuarios WHERE username = ?", (username,)
            ).fetchone()

            if usuario is None or not check_password_hash(usuario["hash"], password):
                erro = "Usuário ou senha inválidos."
            else:
                session.clear()
                session["user_id"] = usuario["id"]
                session["username"] = usuario["username"]
                session.permanent = True
                return redirect(url_for("cozinha"))

    return render_template("login.html", erro=erro)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("cardapio"))

@app.route("/cozinha")
@login_required
def cozinha():
    db = get_db()
    pedidos = buscar_pedidos_ativos(db)
    return render_template("cozinha.html", pedidos=pedidos)


@app.route("/cozinha/historico")
@login_required
def historico_pedidos():
    filtro = request.args.get("status", "todos")
    db = get_db()

    if filtro in ("Entregue", "Cancelado"):
        pedidos_rows = db.execute(
            """
            SELECT id, mesa, observacao, status, total, criado_em
            FROM pedidos
            WHERE status = ?
            ORDER BY id DESC
            """,
            (filtro,),
        ).fetchall()
    else:
        filtro = "todos"
        pedidos_rows = db.execute(
            """
            SELECT id, mesa, observacao, status, total, criado_em
            FROM pedidos
            WHERE status IN ('Entregue', 'Cancelado')
            ORDER BY id DESC
            """
        ).fetchall()

    pedidos = []
    for p in pedidos_rows:
        itens_rows = db.execute(
            """
            SELECT p.nome, ip.quantidade
            FROM itens_pedido ip
            JOIN produtos p ON p.id = ip.produto_id
            WHERE ip.pedido_id = ?
            """,
            (p["id"],),
        ).fetchall()

        pedidos.append({
            "id": p["id"],
            "mesa": p["mesa"],
            "observacao": p["observacao"] or "",
            "status": p["status"],
            "total": p["total"],
            "criado_em": p["criado_em"],
            "itens": itens_rows,
        })

    resumo = db.execute(
        """
        SELECT
            COALESCE(SUM(CASE WHEN status = 'Entregue' THEN 1 ELSE 0 END), 0) AS total_entregues,
            COALESCE(SUM(CASE WHEN status = 'Cancelado' THEN 1 ELSE 0 END), 0) AS total_cancelados,
            COALESCE(SUM(CASE WHEN status = 'Entregue' THEN total ELSE 0 END), 0) AS faturamento
        FROM pedidos
        WHERE status IN ('Entregue', 'Cancelado')
        """
    ).fetchone()

    return render_template(
        "cozinha_historico.html",
        pedidos=pedidos,
        filtro=filtro,
        resumo=resumo,
    )


@app.route("/api/pedidos")
@login_required
def api_pedidos():
    db = get_db()
    pedidos = buscar_pedidos_ativos(db)
    return jsonify(pedidos)


@app.route("/api/pedidos/<int:pedido_id>/status", methods=["POST"])
@login_required
def atualizar_status_pedido(pedido_id):
    dados = request.get_json(silent=True) or {}
    novo_status = str(dados.get("status", "")).strip()

    if novo_status not in STATUS_VALIDOS:
        return jsonify({"erro": "Status inválido."}), 400

    db = get_db()
    pedido = db.execute(
        "SELECT id FROM pedidos WHERE id = ?", (pedido_id,)
    ).fetchone()

    if pedido is None:
        return jsonify({"erro": "Pedido não encontrado."}), 404

    db.execute(
        "UPDATE pedidos SET status = ? WHERE id = ?",
        (novo_status, pedido_id),
    )
    db.commit()

    return jsonify({"id": pedido_id, "status": novo_status})


@app.route("/admin/produtos")
@login_required
def admin_produtos():
    db = get_db()
    produtos = db.execute(
        "SELECT * FROM produtos ORDER BY categoria, nome"
    ).fetchall()

    categorias_rows = db.execute(
        "SELECT DISTINCT categoria FROM produtos ORDER BY categoria"
    ).fetchall()
    categorias = [row["categoria"] for row in categorias_rows]

    return render_template(
        "admin_produtos.html",
        produtos=produtos,
        categorias=categorias,
    )


@app.route("/admin/produtos/novo", methods=["POST"])
@login_required
def criar_produto():
    dados, erro = validar_dados_produto(request.form)
    if erro:
        flash(erro, "danger")
        return redirect(url_for("admin_produtos"))

    db = get_db()
    db.execute(
        """
        INSERT INTO produtos (nome, descricao, categoria, preco, disponivel)
        VALUES (?, ?, ?, ?, 1)
        """,
        (dados["nome"], dados["descricao"], dados["categoria"], dados["preco"]),
    )
    db.commit()

    flash(f'Produto "{dados["nome"]}" adicionado ao cardápio.', "success")
    return redirect(url_for("admin_produtos"))


@app.route("/admin/produtos/<int:produto_id>/disponibilidade", methods=["POST"])
@login_required
def alternar_disponibilidade(produto_id):
    db = get_db()
    produto = db.execute(
        "SELECT id, nome, disponivel FROM produtos WHERE id = ?",
        (produto_id,),
    ).fetchone()

    if produto is None:
        abort(404)

    novo_estado = 0 if produto["disponivel"] else 1
    db.execute(
        "UPDATE produtos SET disponivel = ? WHERE id = ?",
        (novo_estado, produto_id),
    )
    db.commit()

    acao = "ativado" if novo_estado else "pausado"
    flash(f'Produto "{produto["nome"]}" {acao} com sucesso.', "info")
    return redirect(url_for("admin_produtos"))


@app.route("/admin/produtos/<int:produto_id>/editar", methods=["GET", "POST"])
@login_required
def editar_produto(produto_id):
    db = get_db()
    produto = db.execute(
        "SELECT * FROM produtos WHERE id = ?",
        (produto_id,),
    ).fetchone()

    if produto is None:
        abort(404)

    categorias_rows = db.execute(
        "SELECT DISTINCT categoria FROM produtos ORDER BY categoria"
    ).fetchall()
    categorias = [row["categoria"] for row in categorias_rows]

    erro = None

    if request.method == "POST":
        dados, erro = validar_dados_produto(request.form)
        if not erro:
            db.execute(
                """
                UPDATE produtos
                SET nome = ?, descricao = ?, categoria = ?, preco = ?
                WHERE id = ?
                """,
                (
                    dados["nome"],
                    dados["descricao"],
                    dados["categoria"],
                    dados["preco"],
                    produto_id,
                ),
            )
            db.commit()
            flash(f'Produto "{dados["nome"]}" atualizado com sucesso.', "success")
            return redirect(url_for("admin_produtos"))

        produto = {
            "id": produto_id,
            "nome": request.form.get("nome", ""),
            "descricao": request.form.get("descricao", ""),
            "categoria": request.form.get("categoria", ""),
            "preco": request.form.get("preco", ""),
            "disponivel": produto["disponivel"],
        }

    return render_template(
        "admin_produto_editar.html",
        produto=produto,
        categorias=categorias,
        erro=erro,
    )


@app.route("/admin/produtos/<int:produto_id>/excluir", methods=["POST"])
@login_required
def excluir_produto(produto_id):
    db = get_db()
    produto = db.execute(
        "SELECT id, nome FROM produtos WHERE id = ?",
        (produto_id,),
    ).fetchone()

    if produto is None:
        abort(404)

    em_pedidos = db.execute(
        "SELECT COUNT(*) AS total FROM itens_pedido WHERE produto_id = ?",
        (produto_id,),
    ).fetchone()["total"]

    if em_pedidos > 0:
        flash(
            f'Não é possível excluir "{produto["nome"]}" porque ele já está vinculado a pedidos registrados. Use a opção Pausar para ocultá-lo do cardápio.',
            "warning",
        )
        return redirect(url_for("editar_produto", produto_id=produto_id))

    db.execute("DELETE FROM produtos WHERE id = ?", (produto_id,))
    db.commit()

    flash(f'Produto "{produto["nome"]}" excluído com sucesso.', "success")
    return redirect(url_for("admin_produtos"))


if __name__ == "__main__":
    if not os.path.exists(DATABASE):
        init_db()
    app.run(debug=True)