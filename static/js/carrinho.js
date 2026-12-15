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

    function adicionarItem(id, nome, preco, descricao) {
        const existente = carrinho.find(item => item.produto_id === id);
        if (existente) {
            existente.quantidade += 1;
        } else {
            carrinho.push({ produto_id: id, nome, preco, descricao, quantidade: 1 });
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

    // Botões de "+ Adicionar" dos cards do cardápio
    document.querySelectorAll(".btn-adicionar").forEach(botao => {
        botao.addEventListener("click", () => {
            const id = Number(botao.dataset.id);
            const nome = botao.dataset.nome;
            const preco = Number(botao.dataset.preco);
            const descricao = botao.dataset.descricao || "";
            adicionarItem(id, nome, preco, descricao);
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
                        quantidade: item.quantidade,
                        nome_esperado: item.nome,
                        preco_esperado: item.preco,
                        descricao_esperada: item.descricao
                    }))
                })
            });

            const dados = await resposta.json();

            if (!resposta.ok) {
                btnEnviar.textContent = "Enviar Pedido";

                const temIndisponiveis = Array.isArray(dados.ids_indisponiveis) && dados.ids_indisponiveis.length > 0;
                const temAtualizados = Array.isArray(dados.produtos_atualizados) && dados.produtos_atualizados.length > 0;

                if (temIndisponiveis || temAtualizados) {
                    const mensagens = [];

                    // 1. Trata produtos pausados ou excluídos
                    if (temIndisponiveis) {
                        const idsIndisponiveis = dados.ids_indisponiveis.map(Number);

                        const nomesIndisponiveis = carrinho
                            .filter(item => idsIndisponiveis.includes(item.produto_id))
                            .map(item => item.nome);

                        carrinho = carrinho.filter(item => !idsIndisponiveis.includes(item.produto_id));

                        idsIndisponiveis.forEach(id => {
                            const btnCard = document.querySelector(`.btn-adicionar[data-id="${id}"]`);
                            if (btnCard) {
                                btnCard.disabled = true;
                                btnCard.textContent = "Indisponível";
                                btnCard.classList.remove("btn-outline-dark");
                                btnCard.classList.add("btn-outline-secondary");
                            }
                        });

                        if (nomesIndisponiveis.length === 1) {
                            mensagens.push(
                                `O produto "${nomesIndisponiveis[0]}" não está mais disponível e foi removido do carrinho.`
                            );
                        } else if (nomesIndisponiveis.length > 1) {
                            mensagens.push(
                                `Os produtos ${nomesIndisponiveis.join(", ")} não estão mais disponíveis e foram removidos do carrinho.`
                            );
                        }
                    }

                    // 2. Trata produtos que tiveram nome, descrição ou preço alterados
                    if (temAtualizados) {
                        const detalhesAtualizados = [];

                        dados.produtos_atualizados.forEach(novo => {
                            const id = Number(novo.produto_id);
                            const itemCarrinho = carrinho.find(item => item.produto_id === id);

                            if (itemCarrinho) {
                                itemCarrinho.nome = novo.nome;
                                itemCarrinho.preco = Number(novo.preco);
                                itemCarrinho.descricao = novo.descricao || "";
                            }

                            // Atualiza também o card no cardápio da página atual
                            const btnCard = document.querySelector(`.btn-adicionar[data-id="${id}"]`);
                            if (btnCard) {
                                btnCard.dataset.nome = novo.nome;
                                btnCard.dataset.preco = novo.preco;
                                btnCard.dataset.descricao = novo.descricao || "";

                                const card = btnCard.closest(".produto-card");
                                if (card) {
                                    const tituloEl = card.querySelector(".card-title");
                                    const descEl = card.querySelector(".card-text");
                                    const precoEl = card.querySelector(".text-success");
                                    if (tituloEl) tituloEl.textContent = novo.nome;
                                    if (descEl) descEl.textContent = novo.descricao || "";
                                    if (precoEl) precoEl.textContent = formatarBRL(Number(novo.preco));
                                }
                            }

                            detalhesAtualizados.push(`"${novo.nome}"`);
                        });

                        if (detalhesAtualizados.length === 1) {
                            mensagens.push(
                                `O produto ${detalhesAtualizados[0]} teve suas informações atualizadas.`
                            );
                        } else if (detalhesAtualizados.length > 1) {
                            mensagens.push(
                                `Os produtos ${detalhesAtualizados.join(", ")} tiveram informações atualizadas.`
                            );
                        }
                    }

                    // Redesenha carrinho com novos preços/nomes e atualiza o botão
                    renderizarCarrinho();

                    const textoBase = mensagens.join(" ") || dados.erro;
                    const sufixo = carrinho.length > 0
                        ? " O carrinho foi atualizado - confira as alterações e envie o pedido novamente."
                        : "";

                    mostrarErro(`${textoBase}${sufixo}`);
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
