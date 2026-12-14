document.addEventListener("DOMContentLoaded", () => {
    let carrinho = [];

    const containerItens = document.getElementById("carrinho-itens");
    const totalEl = document.getElementById("carrinho-total");
    const inputMesa = document.getElementById("mesa");
    const inputObservacao = document.getElementById("observacao");
    const btnEnviar = document.getElementById("btn-enviar-pedido");
    const erroEl = document.getElementById("erro-pedido");

    function formatarBRL(valor) {
        return valor.toLocaleString("pt-BR", {
            style: "currency",
            currency: "BRL"
        });
    }

    function mostrarErro(mensagem) {
        erroEl.textContent = mensagem;
        erroEl.classList.remove("d-none");
    }

    function limparErro() {
        erroEl.textContent = "";
        erroEl.classList.add("d-none");
    }

    function adicionarItem(id, nome, preco) {
        const existente = carrinho.find(item => item.produto_id === id);
        if (existente) {
            existente.quantidade += 1;
        } else {
            carrinho.push({ produto_id: id, nome, preco, quantidade: 1 });
        }
        renderizarCarrinho();
    }

    function alterarQuantidade(id, delta) {
        const index = carrinho.findIndex(item => item.produto_id === id);
        if (index === -1) return;

        carrinho[index].quantidade += delta;
        if (carrinho[index].quantidade <= 0) {
            carrinho.splice(index, 1);
        }
        renderizarCarrinho();
    }

    function renderizarCarrinho() {
        limparErro();

        if (carrinho.length === 0) {
            containerItens.innerHTML = '<p class="text-muted small mb-0">Nenhum item adicionado ainda.</p>';
            totalEl.textContent = formatarBRL(0);
            btnEnviar.disabled = true;
            return;
        }

        let html = '<ul class="list-group list-group-flush">';
        let total = 0;

        carrinho.forEach(item => {
            const subtotal = item.preco * item.quantidade;
            total += subtotal;

            html += `
                <li class="list-group-item px-0 d-flex justify-content-between align-items-center">
                    <div class="me-2">
                        <div class="small fw-bold">${item.nome}</div>
                        <div class="text-muted small">${formatarBRL(subtotal)}</div>
                    </div>
                    <div class="btn-group btn-group-sm">
                        <button type="button" class="btn btn-outline-secondary btn-menos" data-id="${item.produto_id}">-</button>
                        <span class="btn btn-light disabled fw-bold">${item.quantidade}</span>
                        <button type="button" class="btn btn-outline-secondary btn-mais" data-id="${item.produto_id}">+</button>
                    </div>
                </li>
            `;
        });

        html += "</ul>";
        containerItens.innerHTML = html;
        totalEl.textContent = formatarBRL(total);
        btnEnviar.disabled = false;

        containerItens.querySelectorAll(".btn-menos").forEach(btn => {
            btn.addEventListener("click", () => alterarQuantidade(Number(btn.dataset.id), -1));
        });

        containerItens.querySelectorAll(".btn-mais").forEach(btn => {
            btn.addEventListener("click", () => alterarQuantidade(Number(btn.dataset.id), 1));
        });
    }

    // Botoes de "+ Adicionar" dos cards do cardapio
    document.querySelectorAll(".btn-adicionar").forEach(botao => {
        botao.addEventListener("click", () => {
            const id = Number(botao.dataset.id);
            const nome = botao.dataset.nome;
            const preco = Number(botao.dataset.preco);
            adicionarItem(id, nome, preco);
        });
    });

    // Envio do pedido para o back-end Flask
    btnEnviar.addEventListener("click", async () => {
        limparErro();

        const mesa = parseInt(inputMesa.value, 10);
        if (!mesa || mesa < 1) {
            mostrarErro("Informe um número de mesa válido.");
            inputMesa.focus();
            return;
        }

        if (carrinho.length === 0) {
            mostrarErro("Adicione ao menos um item ao pedido.");
            return;
        }

        btnEnviar.disabled = true;
        btnEnviar.textContent = "Enviando...";

        try {
            const resposta = await fetch("/fazer-pedido", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    mesa: mesa,
                    observacao: inputObservacao.value.trim(),
                    itens: carrinho.map(item => ({
                        produto_id: item.produto_id,
                        quantidade: item.quantidade
                    }))
                })
            });

            const dados = await resposta.json();

            if (!resposta.ok) {
                btnEnviar.textContent = "Enviar Pedido";

                if (Array.isArray(dados.ids_indisponiveis) && dados.ids_indisponiveis.length > 0) {
                    const idsIndisponiveis = dados.ids_indisponiveis.map(Number);

                    // Remove os itens pausados/excluídos do carrinho
                    carrinho = carrinho.filter(item => !idsIndisponiveis.includes(item.produto_id));

                    // Desabilita o botão "+ Adicionar" do item pausado na tela atual
                    idsIndisponiveis.forEach(id => {
                        const btnCard = document.querySelector(`.btn-adicionar[data-id="${id}"]`);
                        if (btnCard) {
                            btnCard.disabled = true;
                            btnCard.textContent = "Indisponível";
                            btnCard.classList.remove("btn-outline-dark");
                            btnCard.classList.add("btn-outline-secondary");
                        }
                    });

                    // Atualiza a lista, o total e o estado do botão (desabilita se o carrinho zerar)
                    renderizarCarrinho();

                    const textoRemocao = idsIndisponiveis.length === 1
                        ? "Ele foi removido do carrinho."
                        : "Eles foram removidos do carrinho.";

                    const sufixo = carrinho.length > 0
                        ? ` ${textoRemocao} Confira o pedido e envie novamente.`
                        : ` ${textoRemocao}`;

                    mostrarErro(`${dados.erro}${sufixo}`);
                    return;
                }

                mostrarErro(dados.erro || "Não foi possível enviar o pedido.");
                btnEnviar.disabled = false;
                return;
            }

            window.location.href = `/pedido/${dados.pedido_id}`;
        } catch (erro) {
            mostrarErro("Erro de conexão com o servidor. Tente novamente.");
            btnEnviar.disabled = false;
            btnEnviar.textContent = "Enviar Pedido";
        }
    });
});
