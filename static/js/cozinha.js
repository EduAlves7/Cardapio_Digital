document.addEventListener("DOMContentLoaded", () => {
    const listaPedidos = document.getElementById("lista-pedidos");
    const statusAtualizacao = document.getElementById("status-atualizacao");
    const erroCozinha = document.getElementById("erro-cozinha");

    const CORES_STATUS = {
        "Pendente": "warning text-dark",
        "Em preparo": "info text-dark",
        "Pronto": "success"
    };

    const PROXIMO_BOTAO = {
        "Pendente": { status: "Em preparo", texto: "Iniciar Preparo", classe: "btn-info" },
        "Em preparo": { status: "Pronto", texto: "Marcar como Pronto", classe: "btn-success" },
        "Pronto": { status: "Entregue", texto: "Marcar como Entregue", classe: "btn-secondary" }
    };

    function escaparHTML(texto) {
        const div = document.createElement("div");
        div.textContent = texto ?? "";
        return div.innerHTML;
    }

    function formatarBRL(valor) {
        return Number(valor).toLocaleString("pt-BR", {
            style: "currency",
            currency: "BRL"
        });
    }

    function mostrarErro(mensagem) {
        erroCozinha.textContent = mensagem;
        erroCozinha.classList.remove("d-none");
    }

    function limparErro() {
        erroCozinha.textContent = "";
        erroCozinha.classList.add("d-none");
    }

    function renderizarPedidos(pedidos) {
        if (!pedidos || pedidos.length === 0) {
            listaPedidos.innerHTML = `
                <div class="col-12">
                    <div class="alert alert-secondary text-center mb-0">
                        Nenhum pedido pendente no momento.
                    </div>
                </div>
            `;
            return;
        }

        listaPedidos.innerHTML = pedidos.map(pedido => {
            const corBadge = CORES_STATUS[pedido.status] || "secondary";
            const proximo = PROXIMO_BOTAO[pedido.status];

            const itensHtml = pedido.itens.map(item => `
                <li class="list-group-item px-0 py-1">
                    <strong>${item.quantidade}x</strong> ${escaparHTML(item.nome)}
                </li>
            `).join("");

            const obsHtml = pedido.observacao
                ? `<div class="alert alert-warning py-2 px-2 small mb-3">
                       <strong>Obs:</strong> ${escaparHTML(pedido.observacao)}
                   </div>`
                : "";

            const botaoHtml = proximo
                ? `<button
                       type="button"
                       class="btn btn-sm ${proximo.classe} fw-bold btn-mudar-status"
                       data-pedido-id="${pedido.id}"
                       data-status="${proximo.status}">
                       ${proximo.texto}
                   </button>`
                : "";

            return `
                <div class="col-md-6 col-lg-4">
                    <div class="card h-100 shadow-sm">
                        <div class="card-header bg-dark text-white d-flex justify-content-between align-items-center">
                            <span class="fw-bold">Pedido #${pedido.id} — Mesa ${pedido.mesa}</span>
                            <span class="badge bg-${corBadge}">${escaparHTML(pedido.status)}</span>
                        </div>

                        <div class="card-body d-flex flex-column">
                            <ul class="list-group list-group-flush mb-3">
                                ${itensHtml}
                            </ul>

                            ${obsHtml}

                            <div class="mt-auto pt-2 border-top d-grid gap-2">
                                ${botaoHtml}
                                <button
                                    type="button"
                                    class="btn btn-sm btn-outline-danger btn-mudar-status"
                                    data-pedido-id="${pedido.id}"
                                    data-status="Cancelado">
                                    Cancelar Pedido
                                </button>
                            </div>
                        </div>

                        <div class="card-footer text-muted small d-flex justify-content-between">
                            <span>${escaparHTML(pedido.criado_em)}</span>
                            <span class="fw-bold">${formatarBRL(pedido.total)}</span>
                        </div>
                    </div>
                </div>
            `;
        }).join("");
    }

    async function carregarPedidos() {
        try {
            const resposta = await fetch("/api/pedidos");
            if (resposta.status === 401) {
                window.location.href = "/login";
                return;
            }
            if (!resposta.ok) {
                throw new Error("Falha ao buscar pedidos.");
            }

            const pedidos = await resposta.json();
            limparErro();
            renderizarPedidos(pedidos);

            const agora = new Date().toLocaleTimeString("pt-BR");
            statusAtualizacao.textContent = `Atualizado automaticamente às ${agora}`;
        } catch (erro) {
            mostrarErro("Não foi possível atualizar os pedidos. Verificando novamente em instantes...");
        }
    }

    async function atualizarStatus(pedidoId, novoStatus, botao) {
        botao.disabled = true;
        botao.textContent = "Atualizando...";

        try {
            const resposta = await fetch(`/api/pedidos/${pedidoId}/status`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ status: novoStatus })
            });

            if (resposta.status === 401) {
                window.location.href = "/login";
                return;
            }

            if (!resposta.ok) {
                const dados = await resposta.json().catch(() => ({}));
                throw new Error(dados.erro || "Erro ao atualizar status.");
            }

            await carregarPedidos();
        } catch (erro) {
            mostrarErro(erro.message);
            botao.disabled = false;
        }
    }

    // Delegação de eventos: continua funcionando após os cards serem recriados
    listaPedidos.addEventListener("click", (evento) => {
        const botao = evento.target.closest(".btn-mudar-status");
        if (!botao) return;

        const pedidoId = botao.dataset.pedidoId;
        const novoStatus = botao.dataset.status;

        if (novoStatus === "Cancelado") {
            const confirmou = window.confirm(`Tem certeza que deseja cancelar o Pedido #${pedidoId}?`);
            if (!confirmou) return;
        }

        atualizarStatus(pedidoId, novoStatus, botao);
    });

    // Atualiza a lista a cada 5 segundos
    carregarPedidos();
    setInterval(carregarPedidos, 5000);
});
