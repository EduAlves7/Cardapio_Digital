document.addEventListener("DOMContentLoaded", () => {
    const badgeStatus = document.getElementById("status-pedido-badge");
    const infoAtualizacao = document.getElementById("info-atualizacao");

    if (!badgeStatus) return;

    const pedidoId = badgeStatus.dataset.pedidoId;
    let statusAtual = badgeStatus.dataset.status;

    const CORES_STATUS = {
        "Pendente": "warning text-dark",
        "Em preparo": "info text-dark",
        "Pronto": "success",
        "Entregue": "secondary",
        "Cancelado": "danger"
    };

    const STATUS_FINAIS = ["Entregue", "Cancelado"];
    let intervalo = null;

    function atualizarInterface(novoStatus) {
        const cor = CORES_STATUS[novoStatus] || "secondary";
        badgeStatus.textContent = novoStatus;
        badgeStatus.className = `badge fs-6 bg-${cor}`;
        badgeStatus.dataset.status = novoStatus;
        statusAtual = novoStatus;
    }

    function encerrarPolling(mensagem) {
        if (intervalo) {
            clearInterval(intervalo);
            intervalo = null;
        }
        if (infoAtualizacao) {
            infoAtualizacao.textContent = mensagem;
        }
    }

    if (STATUS_FINAIS.includes(statusAtual)) {
        encerrarPolling("Pedido finalizado.");
        return;
    }

    async function verificarStatus() {
        try {
            const resposta = await fetch(`/api/pedido/${pedidoId}/status`);

            if (resposta.status === 403 || resposta.status === 404) {
                encerrarPolling("Não foi possível acompanhar este pedido.");
                return;
            }

            if (!resposta.ok) {
                throw new Error("Erro ao consultar status.");
            }

            const dados = await resposta.json();

            if (dados.status !== statusAtual) {
                atualizarInterface(dados.status);
            }

            if (STATUS_FINAIS.includes(dados.status)) {
                encerrarPolling("Pedido finalizado — atualização automática encerrada.");
                return;
            }

            if (infoAtualizacao) {
                const agora = new Date().toLocaleTimeString("pt-BR");
                infoAtualizacao.textContent = `Atualização automática ativa (verificado às ${agora})`;
            }
        } catch (erro) {
            if (infoAtualizacao) {
                infoAtualizacao.textContent = "Reconectando para atualizar o status...";
            }
        }
    }

    intervalo = setInterval(verificarStatus, 10000);
});